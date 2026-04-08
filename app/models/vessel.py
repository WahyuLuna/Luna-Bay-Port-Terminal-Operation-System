from app.extensions import db
from datetime import datetime


class Vessel(db.Model):
    __tablename__ = 'vessels'

    id = db.Column(db.Integer, primary_key=True)
    vessel_name = db.Column(db.String(100), nullable=False)
    voyage_number = db.Column(db.String(50), nullable=False)
    imo_number = db.Column(db.String(20), nullable=True)
    vessel_type = db.Column(db.String(50), nullable=True)
    capacity_teu = db.Column(db.Integer, nullable=True)

    eta = db.Column(db.DateTime, nullable=False)
    etd = db.Column(db.DateTime, nullable=True)
    ata = db.Column(db.DateTime, nullable=True)
    atd = db.Column(db.DateTime, nullable=True)

    status = db.Column(
        db.Enum('SCHEDULED', 'ARRIVED', 'BERTHING', 'LOADING', 'DISCHARGING',
                'DEPARTED', 'CANCELLED', name='vessel_status'),
        nullable=False, default='SCHEDULED'
    )

    berth_number = db.Column(db.String(20), nullable=True)

    containers_to_load = db.Column(db.Integer, default=0)
    containers_to_discharge = db.Column(db.Integer, default=0)
    containers_loaded = db.Column(db.Integer, default=0)
    containers_discharged = db.Column(db.Integer, default=0)

    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint('vessel_name', 'voyage_number', name='uk_voyage'),
    )

    @property
    def actual_loaded_count(self):
        """Hitung jumlah kontainer yang sudah di-loading dari data operasi aktual."""
        from app.models.operation import Operation
        return Operation.query.filter_by(
            vessel_id=self.id,
            operation_type='LOADING',
            status='COMPLETED'
        ).count()

    @property
    def actual_discharged_count(self):
        """Hitung jumlah kontainer yang sudah di-discharge dari data operasi aktual."""
        from app.models.operation import Operation
        return Operation.query.filter_by(
            vessel_id=self.id,
            operation_type='DISCHARGING',
            status='COMPLETED'
        ).count()

    def __repr__(self):
        return f'<Vessel {self.vessel_name} V.{self.voyage_number} [{self.status}]>'
