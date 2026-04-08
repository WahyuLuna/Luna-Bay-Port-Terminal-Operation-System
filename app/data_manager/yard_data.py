from sqlalchemy import func
from app.models.yard import Block, YardSlot
from app.data_manager.base import BaseDataManager
from app.extensions import db


class YardData(BaseDataManager):

    @staticmethod
    def get_all_blocks():
        return Block.query.filter_by(is_active=True).order_by(Block.block_code).all()

    @staticmethod
    def get_block_by_code(block_code):
        return Block.query.filter_by(block_code=block_code).first()

    @staticmethod
    def get_occupancy_ratio():
        total = YardSlot.query.count()
        if total == 0:
            return 0
        occupied = YardSlot.query.filter_by(is_occupied=True).count()
        return round((occupied / total) * 100, 1)

    @staticmethod
    def get_block_summary():
        # Aggregate query menghindari N+1 — satu query untuk semua blok
        occupied_counts = dict(
            db.session.query(
                YardSlot.block_id,
                func.sum(db.cast(YardSlot.is_occupied, db.Integer)).label('occupied')
            ).group_by(YardSlot.block_id).all()
        )

        blocks = Block.query.filter_by(is_active=True).order_by(Block.block_code).all()
        result = []
        for b in blocks:
            capacity = b.max_capacity_teu
            occupied = occupied_counts.get(b.id, 0) or 0
            pct = round((occupied / capacity * 100), 1) if capacity > 0 else 0
            result.append({
                'block_code': b.block_code,
                'block_type': b.block_type,
                'capacity': capacity,
                'occupied': occupied,
                'occupancy_percent': pct,
            })
        return result

    @staticmethod
    def get_slot(block_id, slot_number, row_number, tier_level):
        return YardSlot.query.filter_by(
            block_id=block_id,
            slot_number=slot_number,
            row_number=row_number,
            tier_level=tier_level
        ).first()

    @staticmethod
    def get_block_grid(block_id):
        """Return a dict keyed by (slot, row, tier) for rendering the yard grid."""
        slots = YardSlot.query.filter_by(block_id=block_id).all()
        grid = {}
        for s in slots:
            grid[(s.slot_number, s.row_number, s.tier_level)] = s
        return grid
