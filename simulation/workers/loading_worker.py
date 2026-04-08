"""
Loading Worker
Simulasi: Container IY (yang punya vessel tujuan) → dimuat ke vessel BERTHING (LD)
User role: Operator (OP)
Alur: Ambil container IY+vessel_id → vessel BERTHING → LD → lepas slot yard
"""
import random
from datetime import datetime

from app.extensions import db
from app.models.container import Container
from app.models.operation import Operation
from app.models.yard import YardSlot
from app.models.vessel import Vessel

from simulation.error_logger import log_error
from simulation.workers.base_worker import BaseWorker


class LoadingWorker(BaseWorker):
    """
    Simulasi Operator melakukan loading container ke vessel yang sedang berthing.
    """

    def __init__(self, user_obj, app, state):
        super().__init__(
            name=f"Loading-{user_obj.username}",
            user_obj=user_obj,
            app=app,
            state=state,
            interval_range=(6, 13)
        )

    def work(self):
        self.update_status('LOADING', 'Cek vessel BERTHING untuk muat...')

        # --- 1. Cari vessel BERTHING yang masih butuh container ---
        vessel = Vessel.query.filter(
            Vessel.status == 'BERTHING',
            Vessel.containers_to_load > 0
        ).order_by(db.func.rand()).first()

        if not vessel:
            self.update_status('IDLE', 'Tidak ada vessel siap muat')
            return

        # --- 2. Cari container IY yang punya slot yard (prioritaskan yang ada slot) ---
        # Hanya ambil container yang benar-benar punya yard slot record
        container = Container.query.filter(
            Container.status == 'IY',
            Container.vessel_id == vessel.id,
            Container.current_block.isnot(None)
        ).order_by(db.func.rand()).first()

        if not container:
            # Fallback: ambil IY container tanpa vessel assignment, pastikan ada slot
            container = Container.query.join(
                YardSlot, YardSlot.container_id == Container.id
            ).filter(
                Container.status == 'IY',
                Container.vessel_id.is_(None),
                YardSlot.is_occupied == True,
                Container.current_block.isnot(None)
            ).order_by(db.func.rand()).first()

            if container:
                container.vessel_id = vessel.id
            else:
                self.update_status('IDLE', 'Tidak ada container IY dengan slot valid')
                return

        now = datetime.utcnow()
        self.update_status('LOADING', f'{container.iso_code} → {vessel.vessel_name}')

        # --- 3. Simpan koordinat lama ---
        from_block = container.current_block
        from_slot = container.current_slot
        from_row = container.current_row
        from_tier = container.current_tier

        # --- 4. Verifikasi slot benar-benar ada sebelum lanjut ---
        with self.state.yard_lock:
            slots = YardSlot.query.filter_by(
                container_id=container.id,
                is_occupied=True
            ).all()

            if not slots:
                # Container dari seed_data lama tidak punya slot record — skip, jangan corrupt data
                log_error(
                    worker=self.worker_name,
                    error_type='SLOT_NOT_FOUND',
                    error_message=f"Container {container.iso_code} tidak punya slot yard, skip loading",
                    severity='LOW',
                    user=self.user_obj.username,
                    operation_type='LOADING',
                    container_iso=container.iso_code,
                    vessel_name=vessel.vessel_name
                )
                # Tandai container ini agar tidak dipilih lagi (set vessel_id agar tidak di-loop)
                container.current_block = None
                container.status = 'LD'  # skip ke LD langsung tanpa slot release
                db.session.commit()
                return

            # --- 5. Lepas slot yard ---
            for slot in slots:
                slot.is_occupied = False
                slot.container_id = None
                slot.occupied_at = None

        # --- 6. Update container status → LD ---
        container.status = 'LD'
        container.current_block = None
        container.current_slot = None
        container.current_row = None
        container.current_tier = None

        # --- 7. Buat Operation LOADING ---
        op = Operation(
            container_id=container.id,
            operation_type='LOADING',
            from_block=from_block,
            from_slot=from_slot,
            from_row=from_row,
            from_tier=from_tier,
            vessel_id=vessel.id,
            performed_by=self.user_obj.id,
            operator_id=self.user_obj.id,
            status='COMPLETED',
            started_at=now,
            completed_at=now,
            created_at=now,
            notes=f"Auto loading ke {vessel.vessel_name} via simulator"
        )
        db.session.add(op)

        # --- 8. Atomic decrement containers_to_load ---
        db.session.execute(db.text(
            """UPDATE vessels
               SET containers_to_load = containers_to_load - 1
               WHERE id = :vid AND containers_to_load > 0"""
        ), {'vid': vessel.id})

        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            log_error(
                worker=self.worker_name,
                error_type='DB_INTEGRITY_ERROR',
                error_message=f"Commit gagal untuk LOADING {container.iso_code}: {e}",
                severity='CRITICAL',
                user=self.user_obj.username,
                operation_type='LOADING',
                container_iso=container.iso_code,
                vessel_name=vessel.vessel_name,
                exc=e
            )
            return

        self.push_event(f"LOADING  {container.iso_code} ({container.size}) → {vessel.vessel_name}")
        self.state.inc_stat('loading_today')
