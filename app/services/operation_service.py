import logging
from datetime import datetime
from sqlalchemy import text
from flask import current_app
from app.extensions import db
from app.models.container import Container
from app.models.operation import Operation
from app.data_manager.container_data import ContainerData
from app.data_manager.yard_data import YardData
from app.data_manager.vessel_data import VesselData
from app.data_manager.audit_data import AuditData
from app.services.yard_service import YardService
from app.services.container_service import ContainerService

logger = logging.getLogger(__name__)


class OperationService:

    @staticmethod
    def process_gate_in(iso_code, target_position, user_id, container_data=None, force_weight=False):
        """
        Proses gate-in kontainer.
        - Buat/ambil kontainer
        - Set status GI -> IY
        - Assign yard slot via YardService
        - Catat gate_in_time
        - Buat Operation log
        Return (operation, error_message, warnings)
        """
        iso_code = iso_code.strip().upper()

        # Ambil atau buat kontainer
        container = ContainerData.get_by_iso(iso_code)
        if container:
            # Kontainer sudah ada - validasi statusnya
            if container.status == 'GO':
                return None, (
                    f"Kontainer {iso_code} sudah Gate Out sebelumnya. "
                    "Daftarkan sebagai kontainer baru jika masuk kembali."
                ), []
            if container.status not in ['GI']:
                return None, (
                    f"Kontainer {iso_code} tidak bisa di-gate-in: "
                    f"status saat ini adalah '{container.status_label}'"
                ), []
        else:
            # Buat kontainer baru
            if not container_data:
                return None, f"Kontainer {iso_code} tidak ditemukan. Isi data kontainer untuk registrasi baru.", []

            container, error = ContainerService.create_container(
                {**container_data, 'iso_code': iso_code},
                user_id
            )
            if error:
                return None, error, []

        # Parse target posisi
        if target_position:
            parsed = YardService.parse_position(target_position)
            if not parsed:
                return None, (
                    f"Format posisi tidak valid: '{target_position}'. "
                    "Gunakan format BLOCK-SS-RR-T (contoh: A01-01-01-1)"
                ), []
            block_code, slot, row, tier = parsed
        else:
            # Auto-suggest slot
            result = YardService.find_available_slot(container)
            if not result:
                return None, "Tidak ada slot tersedia di yard. Yard mungkin penuh.", []
            block_code, slot, row, tier = result

        # Validasi penempatan
        valid, errors, warnings = YardService.validate_placement(
            block_code, slot, row, tier, container, force_weight=force_weight
        )
        if not valid:
            return None, "Validasi penempatan gagal: " + "; ".join(errors), warnings

        try:
            # Catat posisi asal (kosong untuk gate-in)
            # Set gate_in_time
            container.gate_in_time = datetime.utcnow()

            # Place di yard
            success, error = YardService.place_container(container, block_code, slot, row, tier)
            if not success:
                return None, error, []

            # Ubah status ke IY via state machine
            success, err = ContainerService.validate_and_set_status(container, 'IY')
            if not success:
                db.session.rollback()
                return None, f"Gagal mengubah status kontainer: {err}", []

            # Buat Operation log
            operation = Operation(
                container_id=container.id,
                operation_type='GATE_IN',
                to_block=block_code,
                to_slot=slot,
                to_row=row,
                to_tier=tier,
                performed_by=user_id,
                status='COMPLETED',
                started_at=datetime.utcnow(),
                completed_at=datetime.utcnow(),
            )
            db.session.add(operation)
            db.session.flush()

            # Audit log
            AuditData.log(
                user_id=user_id,
                action='CREATE',
                table_name='operations',
                record_id=operation.id,
                new_values={
                    'type': 'GATE_IN',
                    'container': iso_code,
                    'position': f"{block_code}-{slot:02d}-{row:02d}-{tier}",
                    'force_weight': force_weight,
                }
            )

            db.session.commit()
            return operation, None, []

        except Exception as e:
            db.session.rollback()
            logger.error(f"Gate-in error untuk {iso_code}: {e}", exc_info=True)
            return None, "Terjadi kesalahan sistem saat memproses gate-in. Silakan hubungi administrator.", []

    @staticmethod
    def process_gate_out(container_id, user_id):
        """
        Proses gate-out kontainer.
        - Validasi tidak ada tier di atas
        - Release slot
        - Set status GO
        - Hitung dwell_time
        - Catat gate_out_time
        Return (operation, error_message)
        """
        container = ContainerData.get_by_id(container_id)
        if not container:
            return None, "Kontainer tidak ditemukan"

        if container.status != 'IY':
            return None, (
                f"Kontainer {container.iso_code} tidak bisa di-gate-out: "
                f"status saat ini adalah '{container.status_label}' (harus 'In Yard')"
            )

        # Simpan posisi lama untuk log
        old_block = container.current_block
        old_slot = container.current_slot
        old_row = container.current_row
        old_tier = container.current_tier

        # Release slot (sudah termasuk validasi tier atas)
        success, error = YardService.release_slot(container)
        if not success:
            return None, error

        try:
            # Set gate_out_time dan hitung dwell_time
            container.gate_out_time = datetime.utcnow()
            container.calculate_dwell_time()

            # Ubah status ke GO via state machine
            success, err = ContainerService.validate_and_set_status(container, 'GO')
            if not success:
                db.session.rollback()
                return None, f"Gagal mengubah status kontainer: {err}"

            # Buat Operation log
            operation = Operation(
                container_id=container.id,
                operation_type='GATE_OUT',
                from_block=old_block,
                from_slot=old_slot,
                from_row=old_row,
                from_tier=old_tier,
                performed_by=user_id,
                status='COMPLETED',
                started_at=datetime.utcnow(),
                completed_at=datetime.utcnow(),
            )
            db.session.add(operation)
            db.session.flush()

            # Audit log
            AuditData.log(
                user_id=user_id,
                action='UPDATE',
                table_name='containers',
                record_id=container.id,
                old_values={'status': 'IY', 'position': f"{old_block}-{old_slot:02d}-{old_row:02d}-{old_tier}" if old_block else None},
                new_values={'status': 'GO', 'gate_out_time': str(container.gate_out_time), 'dwell_time_hours': float(container.dwell_time_hours or 0)},
            )

            db.session.commit()
            return operation, None

        except Exception as e:
            db.session.rollback()
            logger.error(f"Gate-out error untuk container_id={container_id}: {e}", exc_info=True)
            return None, "Terjadi kesalahan sistem saat memproses gate-out. Silakan hubungi administrator."

    @staticmethod
    def process_loading(container_id, vessel_id, user_id):
        """
        Proses loading kontainer ke kapal.
        - Release slot
        - Set status LD
        - Link ke vessel
        - Update vessel.containers_loaded += 1
        Return (operation, error_message)
        """
        container = ContainerData.get_by_id(container_id)
        if not container:
            return None, "Kontainer tidak ditemukan"

        if container.status != 'IY':
            return None, (
                f"Kontainer {container.iso_code} tidak bisa dimuat: "
                f"status saat ini adalah '{container.status_label}' (harus 'In Yard')"
            )

        vessel = VesselData.get_by_id(vessel_id)
        if not vessel:
            return None, "Vessel tidak ditemukan"

        if vessel.status not in ['BERTHING', 'LOADING']:
            return None, (
                f"Vessel '{vessel.vessel_name}' tidak dalam status yang bisa dimuat "
                f"(status: {vessel.status}). Kapal harus sudah berthing."
            )

        # Simpan posisi lama
        old_block = container.current_block
        old_slot = container.current_slot
        old_row = container.current_row
        old_tier = container.current_tier

        # Release slot
        success, error = YardService.release_slot(container)
        if not success:
            return None, error

        try:
            # Update status kontainer via state machine
            success, err = ContainerService.validate_and_set_status(container, 'LD')
            if not success:
                db.session.rollback()
                return None, f"Gagal mengubah status kontainer: {err}"
            container.vessel_id = vessel.id

            # Update vessel loading count (atomic untuk mencegah race condition)
            db.session.execute(
                text("UPDATE vessels SET containers_loaded = COALESCE(containers_loaded, 0) + 1 WHERE id = :id"),
                {"id": vessel.id}
            )

            # Buat Operation log
            operation = Operation(
                container_id=container.id,
                operation_type='LOADING',
                from_block=old_block,
                from_slot=old_slot,
                from_row=old_row,
                from_tier=old_tier,
                vessel_id=vessel.id,
                performed_by=user_id,
                status='COMPLETED',
                started_at=datetime.utcnow(),
                completed_at=datetime.utcnow(),
            )
            db.session.add(operation)
            db.session.flush()

            # Audit log
            AuditData.log(
                user_id=user_id,
                action='UPDATE',
                table_name='containers',
                record_id=container.id,
                old_values={'status': 'IY', 'vessel_id': None},
                new_values={'status': 'LD', 'vessel_id': vessel.id, 'vessel_name': vessel.vessel_name},
            )

            db.session.commit()
            return operation, None

        except Exception as e:
            db.session.rollback()
            logger.error(f"Loading error untuk container_id={container_id}, vessel_id={vessel_id}: {e}", exc_info=True)
            return None, "Terjadi kesalahan sistem saat memproses loading. Silakan hubungi administrator."

    @staticmethod
    def process_discharging(vessel_id, iso_code, target_position, user_id, container_data=None):
        """
        Proses discharging kontainer dari kapal.
        - Buat/ambil kontainer
        - Assign yard slot baru
        - Set status DC -> IY
        - Update vessel.containers_discharged += 1
        Return (operation, error_message)
        """
        iso_code = iso_code.strip().upper()

        vessel = VesselData.get_by_id(vessel_id)
        if not vessel:
            return None, "Vessel tidak ditemukan"

        if vessel.status not in ['BERTHING', 'DISCHARGING']:
            return None, (
                f"Vessel '{vessel.vessel_name}' tidak dalam status yang bisa dibongkar "
                f"(status: {vessel.status}). Kapal harus sudah berthing."
            )

        # Ambil atau buat kontainer
        container = ContainerData.get_by_iso(iso_code)
        if not container:
            if not container_data:
                return None, f"Kontainer {iso_code} tidak ditemukan. Isi data kontainer untuk registrasi."
            container, error = ContainerService.create_container(
                {**container_data, 'iso_code': iso_code},
                user_id
            )
            if error:
                return None, error

        # Parse target posisi
        if target_position:
            parsed = YardService.parse_position(target_position)
            if not parsed:
                return None, f"Format posisi tidak valid: '{target_position}'"
            block_code, slot, row, tier = parsed
        else:
            result = YardService.find_available_slot(container)
            if not result:
                return None, "Tidak ada slot tersedia di yard"
            block_code, slot, row, tier = result

        # Validasi penempatan
        valid, errors, _warnings = YardService.validate_placement(block_code, slot, row, tier, container)
        if not valid:
            return None, "Validasi penempatan gagal: " + "; ".join(errors)

        try:
            # Assign yard slot
            success, error = YardService.place_container(container, block_code, slot, row, tier)
            if not success:
                return None, error

            # Update status via state machine
            success, err = ContainerService.validate_and_set_status(container, 'IY')
            if not success:
                db.session.rollback()
                return None, f"Gagal mengubah status kontainer: {err}"
            container.vessel_id = vessel.id
            container.gate_in_time = datetime.utcnow()

            # Update vessel discharge count (atomic untuk mencegah race condition)
            db.session.execute(
                text("UPDATE vessels SET containers_discharged = COALESCE(containers_discharged, 0) + 1 WHERE id = :id"),
                {"id": vessel.id}
            )

            # Buat Operation log
            operation = Operation(
                container_id=container.id,
                operation_type='DISCHARGING',
                to_block=block_code,
                to_slot=slot,
                to_row=row,
                to_tier=tier,
                vessel_id=vessel.id,
                performed_by=user_id,
                status='COMPLETED',
                started_at=datetime.utcnow(),
                completed_at=datetime.utcnow(),
            )
            db.session.add(operation)
            db.session.flush()

            # Audit log
            AuditData.log(
                user_id=user_id,
                action='CREATE',
                table_name='operations',
                record_id=operation.id,
                new_values={
                    'type': 'DISCHARGING',
                    'container': iso_code,
                    'vessel': vessel.vessel_name,
                    'position': f"{block_code}-{slot:02d}-{row:02d}-{tier}",
                }
            )

            db.session.commit()
            return operation, None

        except Exception as e:
            db.session.rollback()
            logger.error(f"Discharging error untuk vessel_id={vessel_id}, iso_code={iso_code}: {e}", exc_info=True)
            return None, "Terjadi kesalahan sistem saat memproses discharging. Silakan hubungi administrator."

    @staticmethod
    def process_yard_move(container_id, new_position, user_id):
        """
        Proses perpindahan kontainer di dalam yard.
        - Validasi posisi baru
        - Release slot lama
        - Assign slot baru
        - Buat Operation log
        Return (operation, error_message)
        """
        container = ContainerData.get_by_id(container_id)
        if not container:
            return None, "Kontainer tidak ditemukan"

        if container.status != 'IY':
            return None, (
                f"Kontainer {container.iso_code} tidak bisa dipindahkan: "
                f"status saat ini adalah '{container.status_label}' (harus 'In Yard')"
            )

        # Parse posisi baru
        parsed = YardService.parse_position(new_position)
        if not parsed:
            return None, f"Format posisi tidak valid: '{new_position}'"
        new_block, new_slot, new_row, new_tier = parsed

        # Validasi posisi baru != posisi lama
        if (container.current_block == new_block and
                container.current_slot == new_slot and
                container.current_row == new_row and
                container.current_tier == new_tier):
            return None, "Posisi baru sama dengan posisi saat ini"

        # Validasi posisi baru
        valid, errors, _warnings = YardService.validate_placement(new_block, new_slot, new_row, new_tier, container)
        if not valid:
            return None, "Validasi posisi baru gagal: " + "; ".join(errors)

        # Simpan posisi lama
        old_block = container.current_block
        old_slot = container.current_slot
        old_row = container.current_row
        old_tier = container.current_tier

        try:
            # Bungkus release slot lama + assign slot baru dalam satu savepoint (atomik)
            savepoint = db.session.begin_nested()

            success, error = YardService.release_slot(container)
            if not success:
                savepoint.rollback()
                return None, f"Gagal membebaskan slot lama: {error}"

            success, error = YardService.place_container(container, new_block, new_slot, new_row, new_tier)
            if not success:
                savepoint.rollback()
                return None, f"Gagal menempatkan di slot baru: {error}"

            # Status tetap IY (yard move tidak mengubah status)
            container.updated_at = datetime.utcnow()

            operation = Operation(
                container_id=container.id,
                operation_type='YARD_MOVE',
                from_block=old_block,
                from_slot=old_slot,
                from_row=old_row,
                from_tier=old_tier,
                to_block=new_block,
                to_slot=new_slot,
                to_row=new_row,
                to_tier=new_tier,
                performed_by=user_id,
                status='COMPLETED',
                started_at=datetime.utcnow(),
                completed_at=datetime.utcnow(),
            )
            db.session.add(operation)
            db.session.flush()

            AuditData.log(
                user_id=user_id,
                action='UPDATE',
                table_name='containers',
                record_id=container.id,
                old_values={'position': f"{old_block}-{old_slot:02d}-{old_row:02d}-{old_tier}" if old_block else None},
                new_values={'position': f"{new_block}-{new_slot:02d}-{new_row:02d}-{new_tier}"},
            )

            db.session.commit()
            return operation, None

        except Exception as e:
            db.session.rollback()
            logger.error(f"Yard move error untuk container_id={container_id}: {e}", exc_info=True)
            return None, "Terjadi kesalahan sistem saat memproses yard move. Silakan hubungi administrator."
