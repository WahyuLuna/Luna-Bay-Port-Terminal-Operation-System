from app.extensions import db
from datetime import datetime


class Block(db.Model):
    __tablename__ = 'blocks'

    id = db.Column(db.Integer, primary_key=True)
    block_code = db.Column(db.String(10), unique=True, nullable=False)
    block_type = db.Column(db.Enum('GENERAL', 'REEFER', name='block_type_enum'),
                           nullable=False, default='GENERAL')
    total_slots = db.Column(db.Integer, nullable=False, default=14)
    total_rows = db.Column(db.Integer, nullable=False, default=6)
    max_tier = db.Column(db.Integer, nullable=False, default=3)
    is_active = db.Column(db.Boolean, default=True)
    description = db.Column(db.String(200), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    slots = db.relationship('YardSlot', backref='block', cascade='all, delete-orphan')

    @property
    def max_capacity_teu(self):
        return self.total_slots * self.total_rows * self.max_tier

    @property
    def occupied_count(self):
        return YardSlot.query.filter_by(block_id=self.id, is_occupied=True).count()

    @property
    def occupancy_percent(self):
        cap = self.max_capacity_teu
        if cap == 0:
            return 0
        return round((self.occupied_count / cap) * 100, 1)

    def __repr__(self):
        return f'<Block {self.block_code} [{self.block_type}]>'


class YardSlot(db.Model):
    __tablename__ = 'yard_slots'

    id = db.Column(db.Integer, primary_key=True)
    block_id = db.Column(db.Integer, db.ForeignKey('blocks.id'), nullable=False)
    slot_number = db.Column(db.Integer, nullable=False)
    row_number = db.Column(db.Integer, nullable=False)
    tier_level = db.Column(db.Integer, nullable=False)
    container_id = db.Column(db.Integer, db.ForeignKey('containers.id', ondelete='SET NULL'),
                             nullable=True)
    is_occupied = db.Column(db.Boolean, default=False)
    occupied_at = db.Column(db.DateTime, nullable=True)
    released_at = db.Column(db.DateTime, nullable=True)

    __table_args__ = (
        db.UniqueConstraint('block_id', 'slot_number', 'row_number', 'tier_level',
                            name='uk_yard_position'),
    )

    container = db.relationship('Container', backref='yard_slot', foreign_keys=[container_id])

    @property
    def coordinate(self):
        # Gunakan backref `block` yang sudah di-load oleh SQLAlchemy (menghindari N+1 query)
        if self.block:
            return f"{self.block.block_code}-{self.slot_number:02d}-{self.row_number:02d}-{self.tier_level}"
        return "Unknown"

    def __repr__(self):
        status = "OCCUPIED" if self.is_occupied else "EMPTY"
        return f'<YardSlot {self.coordinate} [{status}]>'
