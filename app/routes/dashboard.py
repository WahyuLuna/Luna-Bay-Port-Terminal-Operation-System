from flask import Blueprint, render_template, jsonify, request
from flask_login import login_required
from app.services.auth_service import role_required
from app.data_manager.container_data import ContainerData
from app.data_manager.yard_data import YardData
from app.data_manager.analytics_data import AnalyticsData
from app.data_manager.vessel_data import VesselData
from app.data_manager.operation_data import OperationData

dashboard_bp = Blueprint('dashboard', __name__)


# ------------------------------------------------------------------ #
#  DASHBOARD EKSEKUTIF
# ------------------------------------------------------------------ #
@dashboard_bp.route('/')
@dashboard_bp.route('/dashboard')
@login_required
def main():
    kpi = AnalyticsData.get_daily_kpi()
    throughput_trend = AnalyticsData.get_throughput_summary(days=30)
    occupancy_trend = AnalyticsData.get_yard_occupancy_trend(days=30)
    type_breakdown = AnalyticsData.get_container_type_breakdown()
    dwell_dist = AnalyticsData.get_dwell_time_distribution()
    top_overstay = AnalyticsData.get_top_overstay(limit=10)
    vessel_schedule = AnalyticsData.get_vessel_schedule(days_ahead=14)
    status_counts = ContainerData.get_count_by_status()

    return render_template(
        'dashboard/main.html',
        kpi=kpi,
        throughput_trend=throughput_trend,
        occupancy_trend=occupancy_trend,
        type_breakdown=type_breakdown,
        dwell_dist=dwell_dist,
        top_overstay=top_overstay,
        vessel_schedule=vessel_schedule,
        status_counts=status_counts,
        # legacy
        total_containers=kpi['active_containers'],
        yard_occupancy=kpi['yard_occupancy'],
    )


# ------------------------------------------------------------------ #
#  DASHBOARD SEKTORAL — GATE-IN
# ------------------------------------------------------------------ #
@dashboard_bp.route('/dashboard/gate-in')
@login_required
@role_required(['SA', 'DE', 'DA', 'DR'])
def gate_in():
    kpi = AnalyticsData.get_daily_kpi()
    gate_in_stats = AnalyticsData.get_gate_in_stats(days=30)
    weekly = AnalyticsData.get_weekly_gate_in()
    type_breakdown = AnalyticsData.get_container_type_breakdown()
    recent_ops = OperationData.get_recent_by_type('GATE_IN', limit=20)

    return render_template(
        'dashboard/gate_in.html',
        kpi=kpi,
        gate_in_stats=gate_in_stats,
        weekly=weekly,
        type_breakdown=type_breakdown,
        recent_ops=recent_ops,
    )


# ------------------------------------------------------------------ #
#  DASHBOARD SEKTORAL — LOADING
# ------------------------------------------------------------------ #
@dashboard_bp.route('/dashboard/loading')
@login_required
@role_required(['SA', 'DE', 'DA', 'DR'])
def loading():
    kpi = AnalyticsData.get_daily_kpi()
    loading_stats = AnalyticsData.get_loading_stats(days=30)
    vessel_progress = AnalyticsData.get_loading_progress_per_vessel()
    recent_ops = OperationData.get_recent_by_type('LOADING', limit=20)

    return render_template(
        'dashboard/loading.html',
        kpi=kpi,
        loading_stats=loading_stats,
        vessel_progress=vessel_progress,
        recent_ops=recent_ops,
    )


# ------------------------------------------------------------------ #
#  DASHBOARD SEKTORAL — DISCHARGING
# ------------------------------------------------------------------ #
@dashboard_bp.route('/dashboard/discharging')
@login_required
@role_required(['SA', 'DE', 'DA', 'DR'])
def discharging():
    kpi = AnalyticsData.get_daily_kpi()
    discharging_stats = AnalyticsData.get_discharging_stats(days=30)
    vessel_progress = AnalyticsData.get_discharging_progress_per_vessel()
    recent_ops = OperationData.get_recent_by_type('DISCHARGING', limit=20)
    block_summary = YardData.get_block_summary()

    return render_template(
        'dashboard/discharging.html',
        kpi=kpi,
        discharging_stats=discharging_stats,
        vessel_progress=vessel_progress,
        recent_ops=recent_ops,
        block_summary=block_summary,
    )


# ------------------------------------------------------------------ #
#  JSON API — untuk AJAX chart refresh
# ------------------------------------------------------------------ #
@dashboard_bp.route('/api/dashboard/data/<chart_type>')
@login_required
def dashboard_data(chart_type):
    days = request.args.get('days', 30, type=int)

    if chart_type == 'throughput':
        data = AnalyticsData.get_throughput_summary(days=days)
        return jsonify({'labels': [r['date'] for r in data],
                        'values': [r['total'] for r in data]})

    elif chart_type == 'gate_in':
        data = AnalyticsData.get_gate_in_stats(days=days)
        return jsonify({'labels': [r['date'] for r in data],
                        'values': [r['count'] for r in data]})

    elif chart_type == 'loading':
        data = AnalyticsData.get_loading_stats(days=days)
        return jsonify({'labels': [r['date'] for r in data],
                        'values': [r['count'] for r in data]})

    elif chart_type == 'discharging':
        data = AnalyticsData.get_discharging_stats(days=days)
        return jsonify({'labels': [r['date'] for r in data],
                        'values': [r['count'] for r in data]})

    elif chart_type == 'occupancy_trend':
        data = AnalyticsData.get_yard_occupancy_trend(days=days)
        return jsonify({'labels': [r['date'] for r in data],
                        'values': [r['count'] for r in data]})

    elif chart_type == 'dwell_distribution':
        data = AnalyticsData.get_dwell_time_distribution()
        return jsonify({'labels': list(data.keys()),
                        'values': list(data.values())})

    elif chart_type == 'type_breakdown':
        data = AnalyticsData.get_container_type_breakdown()
        return jsonify({'labels': list(data.keys()),
                        'values': list(data.values())})

    elif chart_type == 'kpi':
        data = AnalyticsData.get_daily_kpi()
        return jsonify(data)

    elif chart_type == 'top_overstay':
        data = AnalyticsData.get_top_overstay(limit=10)
        return jsonify([{
            'iso_code': d['container'].iso_code,
            'days': d['days'],
            'category': d['category'],
            'block': d['container'].current_block or '-',
        } for d in data])

    return jsonify({'error': 'chart_type tidak dikenal'}), 400


# ------------------------------------------------------------------ #
#  CSV EXPORT — manual trigger
# ------------------------------------------------------------------ #
@dashboard_bp.route('/api/export/csv', methods=['POST'])
@login_required
@role_required(['SA', 'DA'])
def trigger_csv_export():
    from app.services.csv_export_service import CsvExportService
    results = CsvExportService.export_all()
    meta = results.get('_meta', {})
    return jsonify({
        'success': meta.get('success', 0),
        'total': meta.get('total', 0),
        'exported_at': meta.get('exported_at', ''),
    })
