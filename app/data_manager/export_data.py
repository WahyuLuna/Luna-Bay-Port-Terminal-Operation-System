from datetime import datetime
from app.models.container import Container
from app.models.vessel import Vessel
from app.models.operation import Operation
from app.models.yard import Block, YardSlot
from app.data_manager.base import BaseDataManager
from app.extensions import db
from sqlalchemy import func


class ExportData(BaseDataManager):

    @staticmethod
    def get_containers_export():
        """Format semua kontainer aktif untuk CSV export."""
        containers = Container.query.order_by(Container.iso_code).all()
        rows = []
        for c in containers:
            rows.append({
                'iso_code': c.iso_code,
                'container_type': c.container_type,
                'size': c.size,
                'teu': c.teu,
                'weight_kg': float(c.weight_kg) if c.weight_kg else 0,
                'status': c.status,
                'current_block': c.current_block or '',
                'current_slot': c.current_slot or '',
                'current_row': c.current_row or '',
                'current_tier': c.current_tier or '',
                'shipper': c.shipper or '',
                'consignee': c.consignee or '',
                'vessel_id': c.vessel_id or '',
                'gate_in_time': c.gate_in_time.isoformat() if c.gate_in_time else '',
                'gate_out_time': c.gate_out_time.isoformat() if c.gate_out_time else '',
                'dwell_time_hours': float(c.dwell_time_hours) if c.dwell_time_hours else '',
                'created_at': c.created_at.isoformat() if c.created_at else '',
            })
        return rows

    @staticmethod
    def get_vessels_export():
        vessels = Vessel.query.order_by(Vessel.eta.desc()).all()
        rows = []
        for v in vessels:
            rows.append({
                'id': v.id,
                'vessel_name': v.vessel_name,
                'voyage_number': v.voyage_number,
                'imo_number': v.imo_number or '',
                'vessel_type': v.vessel_type or '',
                'capacity_teu': v.capacity_teu or '',
                'status': v.status,
                'berth_number': v.berth_number or '',
                'eta': v.eta.isoformat() if v.eta else '',
                'etd': v.etd.isoformat() if v.etd else '',
                'ata': v.ata.isoformat() if v.ata else '',
                'atd': v.atd.isoformat() if v.atd else '',
                'containers_to_load': v.containers_to_load or 0,
                'containers_to_discharge': v.containers_to_discharge or 0,
                'containers_loaded': v.containers_loaded or 0,
                'containers_discharged': v.containers_discharged or 0,
            })
        return rows

    @staticmethod
    def get_operations_export(days=90):
        from datetime import timedelta
        cutoff = datetime.utcnow() - timedelta(days=days)
        operations = Operation.query.filter(
            Operation.created_at >= cutoff
        ).order_by(Operation.created_at.desc()).all()
        rows = []
        for op in operations:
            rows.append({
                'id': op.id,
                'container_id': op.container_id,
                'operation_type': op.operation_type,
                'status': op.status,
                'from_block': op.from_block or '',
                'from_slot': op.from_slot or '',
                'from_row': op.from_row or '',
                'from_tier': op.from_tier or '',
                'to_block': op.to_block or '',
                'to_slot': op.to_slot or '',
                'to_row': op.to_row or '',
                'to_tier': op.to_tier or '',
                'vessel_id': op.vessel_id or '',
                'operator_id': op.operator_id or '',
                'scheduled_at': op.scheduled_at.isoformat() if op.scheduled_at else '',
                'started_at': op.started_at.isoformat() if op.started_at else '',
                'completed_at': op.completed_at.isoformat() if op.completed_at else '',
                'created_at': op.created_at.isoformat() if op.created_at else '',
            })
        return rows

    @staticmethod
    def get_yard_occupancy_export():
        """Export status occupancy per blok."""
        blocks = Block.query.filter_by(is_active=True).order_by(Block.block_code).all()
        rows = []
        for b in blocks:
            rows.append({
                'block_code': b.block_code,
                'block_type': b.block_type,
                'total_slots': b.total_slots,
                'total_rows': b.total_rows,
                'max_tier': b.max_tier,
                'max_capacity_teu': b.max_capacity_teu,
                'occupied_count': b.occupied_count,
                'occupancy_percent': b.occupancy_percent,
                'exported_at': datetime.utcnow().isoformat(),
            })
        return rows

    @staticmethod
    def get_analytics_summary_export(days=30):
        """Export ringkasan analytics harian untuk ML."""
        from datetime import timedelta
        from sqlalchemy import func
        cutoff = datetime.utcnow() - timedelta(days=days)
        rows_query = db.session.query(
            func.date(Operation.created_at).label('date'),
            Operation.operation_type,
            func.count(Operation.id).label('count')
        ).filter(
            Operation.created_at >= cutoff
        ).group_by(
            func.date(Operation.created_at),
            Operation.operation_type
        ).order_by('date', Operation.operation_type).all()

        # Pivot ke format per baris = per tanggal
        date_map = {}
        for r in rows_query:
            d = str(r.date)
            if d not in date_map:
                date_map[d] = {
                    'date': d,
                    'gate_in': 0, 'gate_out': 0,
                    'loading': 0, 'discharging': 0, 'yard_move': 0
                }
            key_map = {
                'GATE_IN': 'gate_in', 'GATE_OUT': 'gate_out',
                'LOADING': 'loading', 'DISCHARGING': 'discharging',
                'YARD_MOVE': 'yard_move'
            }
            k = key_map.get(r.operation_type)
            if k:
                date_map[d][k] = r.count

        return list(date_map.values())
