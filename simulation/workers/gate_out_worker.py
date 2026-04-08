"""
Gate Out Worker
Simulasi: Container IY yang sudah cukup lama (discharged/import) → GATE_OUT ke consignee
User role: Data Entry (DE)
Alur: Ambil container IY (dari discharge) → GATE_OUT → lepas slot yard → dwell time
"""
import random
from datetime import datetime, timedelta

from app.extensions import db
from app.models.container import Container
from app.models.operation import Operation
from app.models.yard import YardSlot

from simulation.error_logger import log_error
from simulation.workers.base_worker import BaseWorker


# Container dianggap siap gate-out setelah minimal N jam di yard
MIN_DWELL_HOURS_FOR_GATE_OUT = 1


class GateOutWorker(BaseWorker):
    """
    Simulasi Data Entry memproses gate-out container import (discharged) ke consignee.
    """

    def __init__(self, user_obj, app, state):
        super().__init__(
            name=f"GateOut-{user_obj.username}",
            user_obj=user_obj,
            app=app,
            state=state,
            interval_range=(8, 16)  # tiap 8-16 detik
        )

    def work(self):
        self.update_status('GATE_OUT', 'Cek container siap keluar...')

        now = datetime.utcnow()
        cutoff = now - timedelta(hours=MIN_DWELL_HOURS_FOR_GATE_OUT)

        # --- 1. Cari container IY yang sudah cukup lama di yard ---
        # Prioritaskan container discharged (tidak punya vessel tujuan loading)
        # atau container import yang vessel_id-nya sudah DEPARTED
        from app.models.vessel import Vessel as _Vessel
        departed_vessel_ids = db.session.query(_Vessel.id).filter_by(status='DEPARTED').subquery()

        container = Container.query.filter(
            Container.status == 'IY',
            Container.gate_in_time <= cutoff,
            Container.current_block.isnot(None),
        ).filter(
            # Container tanpa vessel tujuan (import/discharge) atau vessel sudah departed
            db.or_(
                Container.vessel_id.is_(None),
                Container.vessel_id.in_(departed_vessel_ids)
            )
        ).order_by(Container.gate_in_time.asc()).first()

        if not container:
            # Fallback: ambil container IY mana saja yang sudah lama
            container = Container.query.filter(
                Container.status == 'IY',
                Container.gate_in_time <= cutoff,
                Container.current_block.isnot(None),
            ).order_by(Container.gate_in_time.asc()).first()

        if not container:
            self.update_status('IDLE', 'Tidak ada container siap gate-out')
            return

        self.update_status('GATE_OUT', f'Proses gate-out {container.iso_code}')

        # --- 2. Validasi koordinat ---
        if not container.current_block:
            log_error(
                worker=self.worker_name,
                error_type='INVALID_TRANSITION',
                error_message=f"Container {container.iso_code} status IY tapi koordinat kosong",
                severity='MEDIUM',
                user=self.user_obj.username,
                operation_type='GATE_OUT',
                container_iso=container.iso_code
            )
            # Set ke GO tetap agar tidak loop
            container.status = 'GO'
            container.gate_out_time = now
            container.calculate_dwell_time()
            db.session.commit()
            return

        # --- 3. Simpan koordinat lama ---
        from_block = container.current_block
        from_slot = container.current_slot
        from_row = container.current_row
        from_tier = container.current_tier

        # --- 4. Verifikasi dan lepas slot yard ---
        with self.state.yard_lock:
            slots = YardSlot.query.filter_by(
                container_id=container.id,
                is_occupied=True
            ).all()

            if not slots:
                # Container dari seed_data tidak punya slot record.
                # Gate-out tetap dilanjutkan (slot sudah tidak ada), tidak perlu log error.
                pass
            else:
                for slot in slots:
                    slot.is_occupied = False
                    slot.container_id = None
                    slot.occupied_at = None

        # --- 5. Update container → GO ---
        container.status = 'GO'
        container.gate_out_time = now
        container.current_block = None
        container.current_slot = None
        container.current_row = None
        container.current_tier = None
        container.calculate_dwell_time()

        # --- 6. Buat Operation GATE_OUT ---
        op = Operation(
            container_id=container.id,
            operation_type='GATE_OUT',
            from_block=from_block,
            from_slot=from_slot,
            from_row=from_row,
            from_tier=from_tier,
            performed_by=self.user_obj.id,
            operator_id=self._pick_operator(),
            status='COMPLETED',
            started_at=now,
            completed_at=now,
            created_at=now,
            notes=f"Auto gate-out ke consignee via simulator [{self.user_obj.username}]"
        )
        db.session.add(op)

        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            log_error(
                worker=self.worker_name,
                error_type='DB_INTEGRITY_ERROR',
                error_message=f"Commit gagal untuk GATE_OUT {container.iso_code}: {e}",
                severity='CRITICAL',
                user=self.user_obj.username,
                operation_type='GATE_OUT',
                container_iso=container.iso_code,
                exc=e
            )
            return

        consignee = container.consignee or 'Consignee'
        self.push_event(f"GATE_OUT {container.iso_code} dari {from_block} → {consignee}")
        self.state.inc_stat('gate_out_today')

    def _pick_operator(self):
        from app.models.user import User
        op_users = User.query.filter_by(role='OP').all()
        return random.choice(op_users).id if op_users else None
