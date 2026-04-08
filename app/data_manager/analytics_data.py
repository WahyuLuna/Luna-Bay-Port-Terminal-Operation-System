from datetime import datetime, timedelta
from sqlalchemy import func, case
from app.models.container import Container
from app.models.operation import Operation
from app.models.vessel import Vessel
from app.models.yard import YardSlot
from app.data_manager.base import BaseDataManager
from app.extensions import db, cache


class AnalyticsData(BaseDataManager):

    # ------------------------------------------------------------------ #
    #  KPI RINGKASAN HARI INI
    # ------------------------------------------------------------------ #
    @staticmethod
    @cache.cached(timeout=60, key_prefix='daily_kpi')
    def get_daily_kpi():
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow_start = today_start + timedelta(days=1)

        # Query 1: Gabungkan 4 query operasional menjadi 1 dengan GROUP BY
        op_rows = db.session.query(
            Operation.operation_type,
            func.count(Operation.id).label('cnt')
        ).filter(
            Operation.created_at >= today_start,
            Operation.created_at < tomorrow_start,
            Operation.operation_type.in_(['GATE_IN', 'GATE_OUT', 'LOADING', 'DISCHARGING'])
        ).group_by(Operation.operation_type).all()

        op_counts = {row.operation_type: row.cnt for row in op_rows}
        gate_in_today = op_counts.get('GATE_IN', 0)
        gate_out_today = op_counts.get('GATE_OUT', 0)
        loading_today = op_counts.get('LOADING', 0)
        discharging_today = op_counts.get('DISCHARGING', 0)
        throughput_today = gate_in_today + gate_out_today + loading_today + discharging_today

        # Query 2: Active containers
        active_containers = Container.query.filter(
            Container.status.in_(['GI', 'IY', 'LD', 'DC', 'YM'])
        ).count()

        # Query 3: Gabungkan total_slots dan occupied_slots menjadi 1
        slot_row = db.session.query(
            func.count(YardSlot.id).label('total'),
            func.sum(case((YardSlot.is_occupied == True, 1), else_=0)).label('occupied')
        ).first()
        total_slots = slot_row.total or 0
        occupied_slots = slot_row.occupied or 0
        yard_occupancy = round((occupied_slots / total_slots * 100), 1) if total_slots > 0 else 0

        # Query 4: Vessels in port
        vessels_in_port = Vessel.query.filter(
            Vessel.status.in_(['ARRIVED', 'BERTHING', 'LOADING', 'DISCHARGING'])
        ).count()

        # Query 5: Avg dwell time
        avg_dwell = db.session.query(func.avg(Container.dwell_time_hours)).filter(
            Container.dwell_time_hours.isnot(None)
        ).scalar()
        avg_dwell = round(float(avg_dwell), 1) if avg_dwell else 0

        return {
            'gate_in_today': gate_in_today,
            'gate_out_today': gate_out_today,
            'loading_today': loading_today,
            'discharging_today': discharging_today,
            'throughput_today': throughput_today,
            'active_containers': active_containers,
            'yard_occupancy': yard_occupancy,
            'vessels_in_port': vessels_in_port,
            'avg_dwell_hours': avg_dwell,
        }

    # ------------------------------------------------------------------ #
    #  THROUGHPUT SUMMARY
    # ------------------------------------------------------------------ #
    @staticmethod
    @cache.cached(timeout=120, key_prefix='throughput_summary')
    def get_throughput_summary(period='daily', days=30):
        """Volume total semua operasi per hari/minggu/bulan."""
        cutoff = datetime.utcnow() - timedelta(days=days)
        rows = db.session.query(
            func.date(Operation.created_at).label('date'),
            func.count(Operation.id).label('total')
        ).filter(
            Operation.created_at >= cutoff
        ).group_by(func.date(Operation.created_at)).order_by('date').all()
        return [{'date': str(r.date), 'total': r.total} for r in rows]

    # ------------------------------------------------------------------ #
    #  GATE-IN STATS
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_gate_in_stats(days=30):
        cutoff = datetime.utcnow() - timedelta(days=days)
        rows = db.session.query(
            func.date(Operation.created_at).label('date'),
            func.count(Operation.id).label('count')
        ).filter(
            Operation.operation_type == 'GATE_IN',
            Operation.created_at >= cutoff
        ).group_by(func.date(Operation.created_at)).order_by('date').all()
        return [{'date': str(r.date), 'count': r.count} for r in rows]

    @staticmethod
    def get_gate_in_today():
        today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        return Operation.query.filter(
            Operation.operation_type == 'GATE_IN',
            Operation.created_at >= today_start
        ).order_by(Operation.created_at.desc()).limit(20).all()

    # ------------------------------------------------------------------ #
    #  LOADING STATS
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_loading_stats(days=30):
        cutoff = datetime.utcnow() - timedelta(days=days)
        rows = db.session.query(
            func.date(Operation.created_at).label('date'),
            func.count(Operation.id).label('count')
        ).filter(
            Operation.operation_type == 'LOADING',
            Operation.created_at >= cutoff
        ).group_by(func.date(Operation.created_at)).order_by('date').all()
        return [{'date': str(r.date), 'count': r.count} for r in rows]

    @staticmethod
    def get_loading_progress_per_vessel():
        """Progress loading per vessel yang masih aktif."""
        vessels = Vessel.query.filter(
            Vessel.status.in_(['ARRIVED', 'BERTHING', 'LOADING', 'DISCHARGING'])
        ).all()
        result = []
        for v in vessels:
            total = v.containers_to_load or 0
            done = v.containers_loaded or 0
            pct = round((done / total * 100), 1) if total > 0 else 0
            result.append({
                'vessel_name': v.vessel_name,
                'voyage_number': v.voyage_number,
                'to_load': total,
                'loaded': done,
                'percent': pct,
            })
        return result

    # ------------------------------------------------------------------ #
    #  DISCHARGING STATS
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_discharging_stats(days=30):
        cutoff = datetime.utcnow() - timedelta(days=days)
        rows = db.session.query(
            func.date(Operation.created_at).label('date'),
            func.count(Operation.id).label('count')
        ).filter(
            Operation.operation_type == 'DISCHARGING',
            Operation.created_at >= cutoff
        ).group_by(func.date(Operation.created_at)).order_by('date').all()
        return [{'date': str(r.date), 'count': r.count} for r in rows]

    @staticmethod
    def get_discharging_progress_per_vessel():
        vessels = Vessel.query.filter(
            Vessel.status.in_(['ARRIVED', 'BERTHING', 'LOADING', 'DISCHARGING'])
        ).all()
        result = []
        for v in vessels:
            total = v.containers_to_discharge or 0
            done = v.containers_discharged or 0
            pct = round((done / total * 100), 1) if total > 0 else 0
            result.append({
                'vessel_name': v.vessel_name,
                'voyage_number': v.voyage_number,
                'to_discharge': total,
                'discharged': done,
                'percent': pct,
            })
        return result

    # ------------------------------------------------------------------ #
    #  YARD OCCUPANCY TREND
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_yard_occupancy_trend(days=30):
        """
        Approximasi tren occupancy dari jumlah kontainer aktif per hari.
        Karena tidak ada tabel history snapshot, kita pakai count kontainer
        yang ada di yard pada tanggal tertentu (berdasarkan gate_in_time).
        """
        cutoff = datetime.utcnow() - timedelta(days=days)
        # Hitung berapa kontainer yang gate_in per hari sebagai proxy
        rows = db.session.query(
            func.date(Container.gate_in_time).label('date'),
            func.count(Container.id).label('count')
        ).filter(
            Container.gate_in_time >= cutoff,
            Container.gate_in_time.isnot(None)
        ).group_by(func.date(Container.gate_in_time)).order_by('date').all()
        return [{'date': str(r.date), 'count': r.count} for r in rows]

    # ------------------------------------------------------------------ #
    #  DWELL TIME DISTRIBUTION
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_dwell_time_distribution():
        # Kalkulasi dwell category di level SQL menggunakan CASE WHEN
        now = datetime.utcnow()
        rows = db.session.query(
            case(
                (func.timestampdiff(db.text('HOUR'), Container.gate_in_time, now) < 72, 'SHORT'),
                (func.timestampdiff(db.text('HOUR'), Container.gate_in_time, now) < 168, 'NORMAL'),
                else_='LONG'
            ).label('category'),
            func.count(Container.id).label('count')
        ).filter(
            Container.gate_in_time.isnot(None),
            Container.status.in_(['GI', 'IY', 'YM'])
        ).group_by('category').all()

        dist = {'SHORT': 0, 'NORMAL': 0, 'LONG': 0}
        for row in rows:
            if row.category in dist:
                dist[row.category] = row.count
        return dist

    # ------------------------------------------------------------------ #
    #  CONTAINER TYPE BREAKDOWN
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_container_type_breakdown():
        rows = db.session.query(
            Container.container_type,
            Container.size,
            func.count(Container.id).label('count')
        ).filter(
            Container.status.in_(['GI', 'IY', 'LD', 'DC', 'YM'])
        ).group_by(Container.container_type, Container.size).all()

        result = {}
        for row in rows:
            key = f"{row.size} {row.container_type}"
            result[key] = row.count
        return result

    # ------------------------------------------------------------------ #
    #  TOP OVERSTAY CONTAINERS
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_top_overstay(limit=10):
        # Hitung dwell hours di SQL, ORDER BY & LIMIT di SQL — tidak muat semua ke RAM
        now = datetime.utcnow()
        dwell_hours = func.timestampdiff(db.text('HOUR'), Container.gate_in_time, now)
        rows = db.session.query(
            Container,
            dwell_hours.label('hours')
        ).filter(
            Container.gate_in_time.isnot(None),
            Container.status.in_(['GI', 'IY', 'YM']),
        ).order_by(dwell_hours.desc()).limit(limit).all()

        return [
            {
                'container': c,
                'hours': round(float(h), 1),
                'days': round(float(h) / 24, 1),
                'category': c.dwell_category,
            }
            for c, h in rows
        ]

    # ------------------------------------------------------------------ #
    #  VESSEL SCHEDULE TIMELINE
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_vessel_schedule(days_ahead=30):
        cutoff_past = datetime.utcnow() - timedelta(days=7)
        cutoff_future = datetime.utcnow() + timedelta(days=days_ahead)
        return Vessel.query.filter(
            Vessel.eta >= cutoff_past,
            Vessel.eta <= cutoff_future
        ).order_by(Vessel.eta.asc()).all()

    # ------------------------------------------------------------------ #
    #  WEEKLY GATE-IN TREND
    # ------------------------------------------------------------------ #
    @staticmethod
    @cache.cached(timeout=300, key_prefix='weekly_gate_in')
    def get_weekly_gate_in():
        """Gate-in count per hari untuk 7 hari terakhir."""
        cutoff = datetime.utcnow() - timedelta(days=7)
        rows = db.session.query(
            func.date(Operation.created_at).label('date'),
            func.count(Operation.id).label('count')
        ).filter(
            Operation.operation_type == 'GATE_IN',
            Operation.created_at >= cutoff
        ).group_by(func.date(Operation.created_at)).order_by('date').all()
        return [{'date': str(r.date), 'count': r.count} for r in rows]
