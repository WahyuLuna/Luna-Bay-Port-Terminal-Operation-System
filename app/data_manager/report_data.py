from datetime import datetime, timedelta
from sqlalchemy import func, cast, Date
from app.data_manager.base import BaseDataManager
from app.models.operation import Operation
from app.models.container import Container
from app.models.vessel import Vessel
from app.extensions import db


class ReportData(BaseDataManager):

    # ─── Daily Report ────────────────────────────────────────────────────────

    @staticmethod
    def get_daily_operations(date):
        """Semua operasi pada tanggal tertentu, dikelompokkan per tipe."""
        start = datetime.combine(date, datetime.min.time())
        end = start + timedelta(days=1)

        rows = db.session.query(
            Operation.operation_type,
            func.count(Operation.id).label('total')
        ).filter(
            Operation.created_at >= start,
            Operation.created_at < end,
            Operation.status == 'COMPLETED'
        ).group_by(Operation.operation_type).all()

        return {r.operation_type: r.total for r in rows}

    @staticmethod
    def get_daily_operations_detail(date):
        """Detail operasi harian beserta info kontainer."""
        start = datetime.combine(date, datetime.min.time())
        end = start + timedelta(days=1)

        return db.session.query(Operation, Container).join(
            Container, Operation.container_id == Container.id
        ).filter(
            Operation.created_at >= start,
            Operation.created_at < end,
            Operation.status == 'COMPLETED'
        ).order_by(Operation.operation_type, Operation.created_at).all()

    # ─── Yard Report ─────────────────────────────────────────────────────────

    @staticmethod
    def get_yard_occupancy_by_block():
        """Occupancy per blok: total slot, terisi, kosong."""
        from app.models.yard import Block, YardSlot
        rows = db.session.query(
            Block.block_code,
            Block.block_type,
            func.count(YardSlot.id).label('total_slots'),
            func.sum(
                db.case((YardSlot.is_occupied == True, 1), else_=0)
            ).label('occupied')
        ).join(YardSlot, Block.id == YardSlot.block_id).group_by(
            Block.block_code, Block.block_type
        ).order_by(Block.block_code).all()
        return rows

    @staticmethod
    def get_yard_summary():
        """Total TEU di yard + utilisation rate."""
        from app.models.yard import YardSlot
        total = YardSlot.query.count()
        occupied = YardSlot.query.filter_by(is_occupied=True).count()
        return {
            'total_slots': total,
            'occupied': occupied,
            'free': total - occupied,
            'utilization': round((occupied / total * 100), 2) if total else 0
        }

    # ─── Dwell Time Report ───────────────────────────────────────────────────

    @staticmethod
    def get_dwell_distribution(start_date, end_date):
        """Distribusi dwell time (SHORT/NORMAL/LONG) dalam rentang tanggal."""
        containers = Container.query.filter(
            Container.gate_out_time >= start_date,
            Container.gate_out_time <= end_date,
            Container.dwell_time_hours.isnot(None)
        ).all()

        dist = {'SHORT': 0, 'NORMAL': 0, 'LONG': 0}
        for c in containers:
            dist[c.dwell_category] += 1
        return dist

    @staticmethod
    def get_top_overstay(limit=20):
        """Kontainer dengan dwell time terlama (yang masih di yard)."""
        return Container.query.filter(
            Container.gate_in_time.isnot(None),
            Container.gate_out_time.is_(None),
            Container.status.in_(['IY', 'GI', 'YM'])
        ).order_by(Container.gate_in_time.asc()).limit(limit).all()

    @staticmethod
    def get_dwell_detail(start_date, end_date):
        """Detail semua kontainer dengan dwell time dalam rentang."""
        return Container.query.filter(
            Container.gate_out_time >= start_date,
            Container.gate_out_time <= end_date,
            Container.dwell_time_hours.isnot(None)
        ).order_by(Container.dwell_time_hours.desc()).all()

    # ─── Vessel / Manifest Report ────────────────────────────────────────────

    @staticmethod
    def get_vessel_manifest(vessel_id):
        """Semua kontainer yang terkait dengan vessel (loading & discharging)."""
        loaded = Container.query.filter_by(
            vessel_id=vessel_id, status='LD'
        ).all()

        discharged = db.session.query(Container).join(
            Operation, Container.id == Operation.container_id
        ).filter(
            Operation.vessel_id == vessel_id,
            Operation.operation_type == 'DISCHARGING',
            Operation.status == 'COMPLETED'
        ).all()

        vessel = Vessel.query.get(vessel_id)
        return vessel, loaded, discharged

    @staticmethod
    def get_vessel_operations(vessel_id):
        """Semua operasi terkait vessel."""
        return Operation.query.filter_by(vessel_id=vessel_id).order_by(
            Operation.created_at
        ).all()

    # ─── Throughput Monthly Report ───────────────────────────────────────────

    @staticmethod
    def get_monthly_throughput(month, year):
        """Throughput harian dalam satu bulan (gate-in + gate-out)."""
        start = datetime(year, month, 1)
        if month == 12:
            end = datetime(year + 1, 1, 1)
        else:
            end = datetime(year, month + 1, 1)

        rows = db.session.query(
            cast(Operation.created_at, Date).label('op_date'),
            Operation.operation_type,
            func.count(Operation.id).label('count')
        ).filter(
            Operation.created_at >= start,
            Operation.created_at < end,
            Operation.status == 'COMPLETED',
            Operation.operation_type.in_(['GATE_IN', 'GATE_OUT', 'LOADING', 'DISCHARGING'])
        ).group_by(
            cast(Operation.created_at, Date),
            Operation.operation_type
        ).order_by(cast(Operation.created_at, Date)).all()

        # Susun ke dict: {date: {op_type: count}}
        result = {}
        for r in rows:
            d = str(r.op_date)
            if d not in result:
                result[d] = {'GATE_IN': 0, 'GATE_OUT': 0, 'LOADING': 0, 'DISCHARGING': 0}
            result[d][r.operation_type] = r.count

        return result, start, end

    @staticmethod
    def get_all_vessels():
        return Vessel.query.order_by(Vessel.vessel_name).all()
