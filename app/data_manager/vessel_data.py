from datetime import datetime, timedelta
from app.models.vessel import Vessel
from app.data_manager.base import BaseDataManager
from app.extensions import db


class VesselData(BaseDataManager):

    @staticmethod
    def get_all(page=1, per_page=20):
        query = Vessel.query.order_by(Vessel.eta.desc())
        return VesselData.paginate(query, page, per_page)

    @staticmethod
    def get_all_list():
        return Vessel.query.order_by(Vessel.eta.desc()).all()

    @staticmethod
    def get_active_vessels():
        return Vessel.query.filter(
            Vessel.status.in_(['SCHEDULED', 'ARRIVED', 'BERTHING', 'LOADING', 'DISCHARGING'])
        ).order_by(Vessel.eta.asc()).all()

    @staticmethod
    def get_by_id(vessel_id):
        return Vessel.query.get(vessel_id)

    @staticmethod
    def get_by_voyage(vessel_name, voyage_number):
        return Vessel.query.filter_by(
            vessel_name=vessel_name,
            voyage_number=voyage_number
        ).first()

    @staticmethod
    def create(vessel_name, voyage_number, eta, etd=None, imo_number=None,
               vessel_type=None, capacity_teu=None, berth_number=None,
               containers_to_load=0, containers_to_discharge=0, notes=None):
        vessel = Vessel(
            vessel_name=vessel_name,
            voyage_number=voyage_number,
            eta=eta,
            etd=etd,
            imo_number=imo_number,
            vessel_type=vessel_type,
            capacity_teu=capacity_teu,
            berth_number=berth_number,
            containers_to_load=containers_to_load,
            containers_to_discharge=containers_to_discharge,
            notes=notes,
        )
        try:
            db.session.add(vessel)
            db.session.commit()
            return vessel, None
        except Exception as e:
            db.session.rollback()
            import logging
            logging.getLogger(__name__).error(f"Gagal membuat vessel: {e}", exc_info=True)
            return None, "Gagal menyimpan data vessel. Silakan coba lagi."

    @staticmethod
    def update_status(vessel_id, new_status, ata=None, atd=None):
        vessel = Vessel.query.get(vessel_id)
        if not vessel:
            return None, 'Vessel tidak ditemukan'

        valid_transitions = {
            'SCHEDULED': ['ARRIVED', 'CANCELLED'],
            'ARRIVED': ['BERTHING', 'CANCELLED'],
            'BERTHING': ['LOADING', 'DISCHARGING', 'CANCELLED'],
            'LOADING': ['DISCHARGING', 'DEPARTED', 'CANCELLED'],
            'DISCHARGING': ['LOADING', 'DEPARTED', 'CANCELLED'],
            'DEPARTED': [],
            'CANCELLED': [],
        }
        allowed = valid_transitions.get(vessel.status, [])
        if new_status not in allowed:
            return None, f'Transisi {vessel.status} → {new_status} tidak valid'

        vessel.status = new_status
        if new_status == 'ARRIVED' and ata:
            vessel.ata = ata
        elif new_status == 'ARRIVED':
            vessel.ata = datetime.utcnow()
        if new_status == 'DEPARTED' and atd:
            vessel.atd = atd
        elif new_status == 'DEPARTED':
            vessel.atd = datetime.utcnow()

        vessel.updated_at = datetime.utcnow()
        db.session.commit()
        return vessel, None

    @staticmethod
    def get_schedule_for_timeline(days_back=7, days_ahead=30):
        """Vessel untuk tampilan timeline/gantt."""
        start = datetime.utcnow() - timedelta(days=days_back)
        end = datetime.utcnow() + timedelta(days=days_ahead)
        return Vessel.query.filter(
            Vessel.eta >= start,
            Vessel.eta <= end
        ).order_by(Vessel.eta.asc()).all()

    @staticmethod
    def get_containers_for_vessel(vessel_id):
        from app.models.container import Container
        return Container.query.filter_by(vessel_id=vessel_id).all()
