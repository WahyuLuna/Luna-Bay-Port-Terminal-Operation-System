from app.extensions import db
from datetime import datetime


class Operation(db.Model):
    __tablename__ = 'operations'

    id = db.Column(db.Integer, primary_key=True)
    container_id = db.Column(db.Integer, db.ForeignKey('containers.id'), nullable=False)
    operation_type = db.Column(
        db.Enum('GATE_IN', 'GATE_OUT', 'LOADING', 'DISCHARGING', 'YARD_MOVE',
                name='operation_type_enum'),
        nullable=False
    )

    from_block = db.Column(db.String(10), nullable=True)
    from_slot = db.Column(db.Integer, nullable=True)
    from_row = db.Column(db.Integer, nullable=True)
    from_tier = db.Column(db.Integer, nullable=True)

    to_block = db.Column(db.String(10), nullable=True)
    to_slot = db.Column(db.Integer, nullable=True)
    to_row = db.Column(db.Integer, nullable=True)
    to_tier = db.Column(db.Integer, nullable=True)

    vessel_id = db.Column(db.Integer, db.ForeignKey('vessels.id', ondelete='SET NULL'),
                          nullable=True)
    operator_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'),
                            nullable=True)
    performed_by = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'),
                             nullable=True)

    status = db.Column(
        db.Enum('PENDING', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED',
                name='operation_status_enum'),
        default='PENDING'
    )

    scheduled_at = db.Column(db.DateTime, nullable=True)
    started_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)

    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    __table_args__ = (
        db.Index('ix_operations_type_created', 'operation_type', 'created_at'),
        db.Index('ix_operations_status', 'status'),
        db.Index('ix_operations_container_id', 'container_id'),
        db.Index('ix_operations_vessel_id', 'vessel_id'),
    )

    vessel = db.relationship('Vessel', backref='operations')
    operator = db.relationship('User', foreign_keys=[operator_id], backref='operated_tasks')
    performer = db.relationship('User', foreign_keys=[performed_by], backref='performed_tasks')

    @property
    def from_coordinate(self):
        if self.from_block and self.from_slot is not None and self.from_row is not None:
            return f"{self.from_block}-{self.from_slot:02d}-{self.from_row:02d}-{self.from_tier}"
        return "-"

    @property
    def to_coordinate(self):
        if self.to_block and self.to_slot is not None and self.to_row is not None:
            return f"{self.to_block}-{self.to_slot:02d}-{self.to_row:02d}-{self.to_tier}"
        return "-"

    @property
    def type_label(self):
        labels = {
            'GATE_IN': 'Gate In',
            'GATE_OUT': 'Gate Out',
            'LOADING': 'Loading',
            'DISCHARGING': 'Discharging',
            'YARD_MOVE': 'Yard Move'
        }
        return labels.get(self.operation_type, self.operation_type)

    def __repr__(self):
        return f'<Operation {self.operation_type} #{self.id} [{self.status}]>'
