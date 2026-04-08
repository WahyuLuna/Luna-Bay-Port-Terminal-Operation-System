"""
Discharging Worker
Simulasi: Container dibongkar dari vessel (BERTHING) → masuk ke yard (IY)
User role: Operator (OP)
Alur: Vessel BERTHING → buat container DC → assign yard slot → status IY
"""
import random
from datetime import datetime

from app.extensions import db
from app.models.container import Container
from app.models.operation import Operation
from app.models.yard import Block, YardSlot
from app.models.vessel import Vessel

from simulation.error_logger import log_error
from simulation.workers.base_worker import (
    BaseWorker, generate_iso_code,
    SHIPPERS, CONSIGNEES, CARGO_DESCS, random_seal
)


class DischargingWorker(BaseWorker):
    """
    Simulasi Operator melakukan discharging dari vessel ke yard.
    """

    def __init__(self, user_obj, app, state):
        super().__init__(
            name=f"Discharging-{user_obj.username}",
            user_obj=user_obj,
            app=app,
            state=state,
            interval_range=(5, 11)  # tiap 5-11 detik
        )

    def work(self):
        self.update_status('DISCHARGING', 'Cek vessel BERTHING...')

        # --- 1. Atomic decrement containers_to_discharge langsung di DB ---
        # Hindari deadlock: gunakan UPDATE atomic tanpa SELECT dulu
        # Pilih vessel BERTHING secara random, lalu decrement atomik
        vessel = Vessel.query.filter(
            Vessel.status == 'BERTHING',
            Vessel.containers_to_discharge > 0
        ).order_by(db.func.rand()).first()

        if not vessel:
            self.update_status('IDLE', 'Tidak ada vessel BERTHING dengan sisa discharge')
            return

        # Atomic decrement — tidak perlu lock Python, aman dari race condition
        rows_affected = db.session.execute(db.text(
            """UPDATE vessels
               SET containers_to_discharge = containers_to_discharge - 1
               WHERE id = :vid AND containers_to_discharge > 0 AND status = 'BERTHING'"""
        ), {'vid': vessel.id}).rowcount
        db.session.commit()

        if rows_affected == 0:
            # Vessel sudah habis atau diambil thread lain — skip
            self.update_status('IDLE', f'{vessel.vessel_name} sudah selesai discharge')
            return

        # Refresh untuk dapat nilai terkini
        db.session.refresh(vessel)
        remaining = vessel.containers_to_discharge

        # --- 2. Generate container yang dibongkar ---
        is_reefer = random.random() < 0.10
        is_40ft = random.random() < 0.35
        c_type = 'REEFER' if is_reefer else 'DRY'
        c_size = '40FT' if is_40ft else '20FT'
        iso = generate_iso_code(self.state.used_iso_codes)
        now = datetime.utcnow()

        self.update_status('DISCHARGING', f'{vessel.vessel_name} → {iso}')

        try:
            container = Container(
                iso_code=iso,
                container_type=c_type,
                size=c_size,
                weight_kg=round(random.uniform(5000, 28000), 2),
                teu=2 if is_40ft else 1,
                shipper=random.choice(SHIPPERS),
                consignee=random.choice(CONSIGNEES),
                cargo_desc=random.choice(CARGO_DESCS),
                seal_number=random_seal(),
                status='DC',
                gate_in_time=now,
                vessel_id=vessel.id,
                created_by=self.user_obj.id,
            )
            db.session.add(container)
            db.session.flush()

        except Exception as e:
            db.session.rollback()
            log_error(
                worker=self.worker_name,
                error_type='DB_INTEGRITY_ERROR',
                error_message=f"Gagal create container discharge {iso}: {e}",
                severity='HIGH',
                user=self.user_obj.username,
                operation_type='DISCHARGING',
                container_iso=iso,
                vessel_name=vessel.vessel_name,
                exc=e
            )
            self.state.used_iso_codes.discard(iso)
            return

        # --- 3. Assign ke yard slot (lock agar tidak race condition) ---
        block_type = 'REEFER' if is_reefer else 'GENERAL'
        with self.state.yard_lock:
            placed = self._assign_yard_slot(container, block_type, now)
            if not placed:
                placed = self._assign_yard_slot(container, 'GENERAL', now)

        if not placed:
            log_error(
                worker=self.worker_name,
                error_type='YARD_FULL',
                error_message=f"Yard penuh saat discharge {iso} dari {vessel.vessel_name}",
                severity='HIGH',
                user=self.user_obj.username,
                operation_type='DISCHARGING',
                container_iso=iso,
                vessel_name=vessel.vessel_name
            )
            # Tetap simpan container dengan status DC (belum di-yard)
            db.session.commit()
            self.push_event(f"DISCHARG {iso} dari {vessel.vessel_name} - YARD PENUH")
            self.state.inc_stat('discharging_today')
            return

        # --- 4. Buat Operation DISCHARGING ---
        op = Operation(
            container_id=container.id,
            operation_type='DISCHARGING',
            from_block=None,
            to_block=container.current_block,
            to_slot=container.current_slot,
            to_row=container.current_row,
            to_tier=container.current_tier,
            vessel_id=vessel.id,
            performed_by=self.user_obj.id,
            operator_id=self.user_obj.id,
            status='COMPLETED',
            started_at=now,
            completed_at=now,
            created_at=now,
            notes=f"Auto discharge dari {vessel.vessel_name} via simulator"
        )
        db.session.add(op)

        # Cek apakah vessel sudah habis discharge setelah decrement
        if remaining == 0:
            vessel.atd = now
            vessel.status = 'DEPARTED'
            self.state.push_event(f"[operator] VESSEL {vessel.vessel_name} selesai DISCHARGING → DEPARTED")

        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            log_error(
                worker=self.worker_name,
                error_type='DB_INTEGRITY_ERROR',
                error_message=f"Commit gagal untuk DISCHARGING {iso}: {e}",
                severity='CRITICAL',
                user=self.user_obj.username,
                operation_type='DISCHARGING',
                container_iso=iso,
                vessel_name=vessel.vessel_name,
                exc=e
            )
            return

        coord = container.coordinate
        self.push_event(f"DISCHARG {iso} ({c_size}) dari {vessel.vessel_name} → {coord}")
        self.state.inc_stat('discharging_today')

    def _assign_yard_slot(self, container: Container, block_type: str, now: datetime) -> bool:
        blocks = Block.query.filter_by(block_type=block_type).all()
        random.shuffle(blocks)
        is_40ft = container.size == '40FT'

        for block in blocks:
            for slot_num in range(1, block.total_slots + 1):
                if is_40ft and slot_num % 2 == 0:
                    continue
                for row_num in range(1, block.total_rows + 1):
                    slot = YardSlot.query.filter_by(
                        block_id=block.id,
                        slot_number=slot_num,
                        row_number=row_num,
                        tier_level=1,
                        is_occupied=False
                    ).first()

                    if not slot:
                        continue

                    if is_40ft:
                        slot2 = YardSlot.query.filter_by(
                            block_id=block.id,
                            slot_number=slot_num + 1,
                            row_number=row_num,
                            tier_level=1,
                            is_occupied=False
                        ).first()
                        if not slot2:
                            continue
                        slot2.is_occupied = True
                        slot2.container_id = container.id
                        slot2.occupied_at = now

                    slot.is_occupied = True
                    slot.container_id = container.id
                    slot.occupied_at = now

                    container.current_block = block.block_code
                    container.current_slot = slot_num
                    container.current_row = row_num
                    container.current_tier = 1
                    container.status = 'IY'
                    return True
        return False
