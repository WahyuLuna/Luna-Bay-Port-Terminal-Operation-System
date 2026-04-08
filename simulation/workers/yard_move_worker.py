"""
Yard Move Worker
Simulasi: Operator melakukan reorganisasi / relokasi container di dalam yard (YM)
User role: Operator (OP)
Alur: Pilih container IY → pindah ke slot lain → Operation YARD_MOVE
"""
import random
from datetime import datetime

from app.extensions import db
from app.models.container import Container
from app.models.operation import Operation
from app.models.yard import Block, YardSlot

from simulation.error_logger import log_error
from simulation.workers.base_worker import BaseWorker


class YardMoveWorker(BaseWorker):
    """
    Simulasi Operator memindahkan container dalam yard (housekeeping / re-stacking).
    Frekuensi lebih rendah karena yard move relatif jarang.
    """

    def __init__(self, user_obj, app, state):
        super().__init__(
            name=f"YardMove-{user_obj.username}",
            user_obj=user_obj,
            app=app,
            state=state,
            interval_range=(20, 40)  # tiap 20-40 detik
        )

    def work(self):
        self.update_status('YARD_MOVE', 'Cek container untuk restack...')

        # --- 1. Pilih container IY yang bisa dipindah ---
        container = Container.query.filter(
            Container.status == 'IY',
            Container.current_block.isnot(None),
        ).order_by(db.func.rand()).first()

        if not container:
            self.update_status('IDLE', 'Tidak ada container untuk yard move')
            return

        now = datetime.utcnow()
        self.update_status('YARD_MOVE', f'Restack {container.iso_code}')

        # --- 2. Simpan posisi lama ---
        old_block = container.current_block
        old_slot = container.current_slot
        old_row = container.current_row
        old_tier = container.current_tier

        # --- 3 & 4. Cari slot baru + lepas slot lama dalam satu lock ---
        block_type = 'REEFER' if container.container_type == 'REEFER' else 'GENERAL'

        with self.state.yard_lock:
            new_slot_found = self._find_new_slot(container, block_type, old_block, now)

            if not new_slot_found:
                log_error(
                    worker=self.worker_name,
                    error_type='YARD_MOVE_NO_SLOT',
                    error_message=f"Tidak ada slot tujuan untuk yard move {container.iso_code}",
                    severity='LOW',
                    user=self.user_obj.username,
                    operation_type='YARD_MOVE',
                    container_iso=container.iso_code
                )
                self.update_status('IDLE', 'Tidak ada slot tujuan tersedia')
                return

            old_slots = YardSlot.query.filter_by(
                container_id=container.id,
                is_occupied=True
            ).all()

            for slot in old_slots:
                slot.is_occupied = False
                slot.container_id = None
                slot.occupied_at = None

        if not old_slots:
            log_error(
                worker=self.worker_name,
                error_type='ORPHAN_OPERATION',
                error_message=f"Container {container.iso_code} IY tapi slot lama tidak ditemukan",
                severity='MEDIUM',
                user=self.user_obj.username,
                operation_type='YARD_MOVE',
                container_iso=container.iso_code
            )

        # --- 5. Status container sementara YM ---
        container.status = 'YM'

        # --- 6. Buat Operation YARD_MOVE ---
        op = Operation(
            container_id=container.id,
            operation_type='YARD_MOVE',
            from_block=old_block,
            from_slot=old_slot,
            from_row=old_row,
            from_tier=old_tier,
            to_block=container.current_block,
            to_slot=container.current_slot,
            to_row=container.current_row,
            to_tier=container.current_tier,
            performed_by=self.user_obj.id,
            operator_id=self.user_obj.id,
            status='COMPLETED',
            started_at=now,
            completed_at=now,
            created_at=now,
            notes=f"Auto yard move via simulator [{self.user_obj.username}]"
        )
        db.session.add(op)

        # Container kembali ke IY setelah dipindah
        container.status = 'IY'

        try:
            db.session.commit()
        except Exception as e:
            db.session.rollback()
            log_error(
                worker=self.worker_name,
                error_type='DB_INTEGRITY_ERROR',
                error_message=f"Commit gagal untuk YARD_MOVE {container.iso_code}: {e}",
                severity='CRITICAL',
                user=self.user_obj.username,
                operation_type='YARD_MOVE',
                container_iso=container.iso_code,
                exc=e
            )
            return

        new_coord = container.coordinate
        self.push_event(
            f"YARD_MOV {container.iso_code}: {old_block}-{old_slot:02d}-{old_row:02d} → {new_coord}"
        )
        self.state.inc_stat('yard_move_today')

    def _find_new_slot(self, container: Container, block_type: str, exclude_block: str, now: datetime) -> bool:
        """Cari slot baru di block berbeda dari posisi sekarang."""
        blocks = Block.query.filter(
            Block.block_type == block_type,
            Block.block_code != exclude_block
        ).all()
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
                    return True

        return False
