"""
Gate In Worker
Simulasi: Truck datang membawa container → GATE_IN → assign ke yard slot (IY)
User role: Data Entry (DE)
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


class GateInWorker(BaseWorker):
    """
    Simulasi Data Entry melakukan gate-in container baru.
    Alur: Create container (GI) → cari slot yard → assign (IY) → buat Operation.
    """

    def __init__(self, user_obj, app, state):
        super().__init__(
            name=f"GateIn-{user_obj.username}",
            user_obj=user_obj,
            app=app,
            state=state,
            interval_range=(4, 9)  # tiap 4-9 detik
        )

    def work(self):
        self.update_status('GATE_IN', 'Menunggu truck masuk...')

        # --- 1. Generate container baru ---
        is_reefer = random.random() < 0.12
        is_40ft = random.random() < 0.38
        c_type = 'REEFER' if is_reefer else 'DRY'
        c_size = '40FT' if is_40ft else '20FT'
        iso = generate_iso_code(self.state.used_iso_codes)
        now = datetime.utcnow()

        # Tentukan apakah container ini punya vessel tujuan (outbound/export)
        vessel_id = None
        vessel_name = '-'
        scheduled_vessels = Vessel.query.filter(
            Vessel.status.in_(['SCHEDULED', 'ARRIVED'])
        ).all()
        if scheduled_vessels and random.random() < 0.4:
            v = random.choice(scheduled_vessels)
            vessel_id = v.id
            vessel_name = v.vessel_name

        self.update_status('GATE_IN', f'Registrasi container {iso}')

        try:
            container = Container(
                iso_code=iso,
                container_type=c_type,
                size=c_size,
                weight_kg=round(random.uniform(4500, 29000), 2),
                teu=2 if is_40ft else 1,
                shipper=random.choice(SHIPPERS),
                consignee=random.choice(CONSIGNEES),
                cargo_desc=random.choice(CARGO_DESCS),
                seal_number=random_seal(),
                status='GI',
                gate_in_time=now,
                vessel_id=vessel_id,
                created_by=self.user_obj.id,
            )
            db.session.add(container)
            db.session.flush()  # dapat container.id

        except Exception as e:
            db.session.rollback()
            log_error(
                worker=self.worker_name,
                error_type='DUPLICATE_ISO' if 'Duplicate' in str(e) else 'DB_INTEGRITY_ERROR',
                error_message=f"Gagal create container {iso}: {e}",
                severity='HIGH',
                user=self.user_obj.username,
                operation_type='GATE_IN',
                container_iso=iso,
                exc=e
            )
            self.state.used_iso_codes.discard(iso)
            return

        # --- 2. Cari slot yard (lock agar tidak race condition antar thread) ---
        block_type = 'REEFER' if is_reefer else 'GENERAL'
        with self.state.yard_lock:
            placed = self._assign_yard_slot(container, block_type, now)

            if not placed:
                alt_type = 'GENERAL' if is_reefer else 'REEFER'
                placed = self._assign_yard_slot(container, alt_type, now)

        if not placed:
            log_error(
                worker=self.worker_name,
                error_type='YARD_FULL',
                error_message=f"Tidak ada slot tersedia untuk {iso} ({c_type}, {c_size}). Container tetap status GI.",
                severity='HIGH',
                user=self.user_obj.username,
                operation_type='GATE_IN',
                container_iso=iso,
                vessel_name=vessel_name
            )
            # Container tetap tersimpan dengan status GI
            db.session.commit()
            self.push_event(f"GATE_IN {iso} ({c_size} {c_type}) - YARD PENUH, status GI")
            self.state.inc_stat('gate_in_today')
            return

        # --- 3. Buat Operation GATE_IN ---
        op = Operation(
            container_id=container.id,
            operation_type='GATE_IN',
            to_block=container.current_block,
            to_slot=container.current_slot,
            to_row=container.current_row,
            to_tier=container.current_tier,
            vessel_id=vessel_id,
            performed_by=self.user_obj.id,
            operator_id=self._pick_operator(),
            status='COMPLETED',
            started_at=now,
            completed_at=now,
            created_at=now,
            notes=f"Auto gate-in via simulator [{self.user_obj.username}]"
        )
        db.session.add(op)

        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            log_error(
                worker=self.worker_name,
                error_type='DB_INTEGRITY_ERROR',
                error_message=f"Commit gagal untuk GATE_IN {iso}: {e}",
                severity='CRITICAL',
                user=self.user_obj.username,
                operation_type='GATE_IN',
                container_iso=iso,
                exc=e
            )
            return

        coord = container.coordinate
        self.push_event(f"GATE_IN  {iso} ({c_size} {c_type}) → {coord}")
        self.state.inc_stat('gate_in_today')

    def _assign_yard_slot(self, container: Container, block_type: str, now: datetime) -> bool:
        """Cari dan assign slot yard. Return True jika berhasil."""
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

    def _pick_operator(self):
        """Ambil operator user secara acak."""
        from app.models.user import User
        op_users = User.query.filter_by(role='OP').all()
        return random.choice(op_users).id if op_users else None
