from app.extensions import db
from datetime import datetime


class Container(db.Model):
    __tablename__ = 'containers'

    id = db.Column(db.Integer, primary_key=True)
    iso_code = db.Column(db.String(11), unique=True, nullable=False)
    container_type = db.Column(db.Enum('DRY', 'REEFER', name='container_type_enum'),
                               nullable=False, default='DRY')
    size = db.Column(db.Enum('20FT', '40FT', name='container_size_enum'),
                     nullable=False, default='20FT')
    weight_kg = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    teu = db.Column(db.Integer, nullable=False, default=1)

    shipper = db.Column(db.String(200), nullable=True)
    consignee = db.Column(db.String(200), nullable=True)
    cargo_desc = db.Column(db.Text, nullable=True)
    seal_number = db.Column(db.String(50), nullable=True)

    status = db.Column(db.Enum('GI', 'IY', 'LD', 'DC', 'YM', 'GO', name='container_status'),
                       nullable=False, default='GI')
    current_block = db.Column(db.String(10), nullable=True)
    current_slot = db.Column(db.Integer, nullable=True)
    current_row = db.Column(db.Integer, nullable=True)
    current_tier = db.Column(db.Integer, nullable=True)

    vessel_id = db.Column(db.Integer, db.ForeignKey('vessels.id', ondelete='SET NULL'),
                          nullable=True)
    gate_in_time = db.Column(db.DateTime, nullable=True)
    gate_out_time = db.Column(db.DateTime, nullable=True)
    dwell_time_hours = db.Column(db.Numeric(10, 2), nullable=True)

    notes = db.Column(db.Text, nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'),
                           nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.Index('ix_containers_status', 'status'),
        db.Index('ix_containers_gate_in_time', 'gate_in_time'),
        db.Index('ix_containers_block', 'current_block'),
    )

    vessel = db.relationship('Vessel', backref='containers')
    documents = db.relationship('Document', backref='container', cascade='all, delete-orphan')
    operations = db.relationship('Operation', backref='container')
    creator = db.relationship('User', backref='created_containers', foreign_keys=[created_by])

    @property
    def coordinate(self):
        if self.current_block and self.current_slot is not None and self.current_row is not None:
            return (f"{self.current_block}-{self.current_slot:02d}-"
                    f"{self.current_row:02d}-{self.current_tier}")
        return "Unassigned"

    @property
    def is_reefer(self):
        return self.container_type == 'REEFER'

    @property
    def dwell_category(self):
        if not self.dwell_time_hours:
            if self.gate_in_time and not self.gate_out_time:
                delta = datetime.utcnow() - self.gate_in_time
                hours = delta.total_seconds() / 3600
            else:
                return 'N/A'
        else:
            hours = float(self.dwell_time_hours)
        if hours < 72:
            return 'SHORT'
        elif hours < 168:
            return 'NORMAL'
        else:
            return 'LONG'

    def calculate_dwell_time(self):
        if self.gate_in_time and self.gate_out_time:
            delta = self.gate_out_time - self.gate_in_time
            self.dwell_time_hours = round(delta.total_seconds() / 3600, 2)
        elif self.gate_out_time and not self.gate_in_time:
            import logging
            logging.getLogger(__name__).warning(
                f"Container {self.iso_code} di-gate-out tanpa gate_in_time — "
                "dwell_time tidak dapat dihitung."
            )

    @property
    def status_label(self):
        labels = {
            'GI': 'Gate In',
            'IY': 'In Yard',
            'LD': 'Loading',
            'DC': 'Discharging',
            'YM': 'Yard Move',
            'GO': 'Gate Out'
        }
        return labels.get(self.status, self.status)

    def __repr__(self):
        return f'<Container {self.iso_code} [{self.status}]>'
