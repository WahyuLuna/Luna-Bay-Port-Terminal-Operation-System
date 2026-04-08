from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required
from app.services.auth_service import role_required

ml_bp = Blueprint('ml', __name__)


# ------------------------------------------------------------------ #
#  HALAMAN PREDIKSI INTERAKTIF
# ------------------------------------------------------------------ #
@ml_bp.route('/ml/predict')
@login_required
@role_required(['SA', 'DA', 'DR'])
def predict_page():
    from app.services.ml_service import get_all_model_performances, csv_status
    performances = get_all_model_performances()
    csv_info = csv_status()
    return render_template(
        'dashboard/ml_predict.html',
        performances=performances,
        csv_info=csv_info,
    )


# ------------------------------------------------------------------ #
#  API — FORECAST
# ------------------------------------------------------------------ #
@ml_bp.route('/api/ml/forecast', methods=['POST'])
@login_required
@role_required(['SA', 'DA', 'DR'])
def api_forecast():
    data    = request.get_json(silent=True) or {}
    metric  = data.get('metric', 'gate_in')
    periods = int(data.get('periods', 30))

    if metric not in ('gate_in', 'gate_out', 'loading', 'discharging', 'throughput'):
        return jsonify({'error': 'metric tidak valid'}), 400
    if periods not in (7, 14, 30, 90):
        return jsonify({'error': 'periods harus 7, 14, 30, atau 90'}), 400

    try:
        from app.services.ml_service import predict
        result = predict(metric=metric, periods=periods)
        return jsonify({'status': 'ok', 'data': result})
    except FileNotFoundError as e:
        return jsonify({'error': str(e)}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ------------------------------------------------------------------ #
#  API — RETRAIN
# ------------------------------------------------------------------ #
@ml_bp.route('/api/ml/retrain', methods=['POST'])
@login_required
@role_required(['SA', 'DA'])
def api_retrain():
    data   = request.get_json(silent=True) or {}
    metric = data.get('metric', 'gate_in')

    if metric not in ('gate_in', 'gate_out', 'loading', 'discharging', 'throughput'):
        return jsonify({'error': 'metric tidak valid'}), 400

    # Ekspor CSV terbaru sebelum retrain
    try:
        from app.services.csv_export_service import CsvExportService
        CsvExportService.export_analytics_summary()
    except Exception as e:
        return jsonify({'error': f'Gagal export CSV: {e}'}), 500

    try:
        from app.services.ml_service import train_model
        meta = train_model(metric=metric)
        return jsonify({'status': 'ok', 'meta': meta})
    except FileNotFoundError as e:
        return jsonify({'error': str(e)}), 404
    except ImportError as e:
        return jsonify({'error': str(e)}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ------------------------------------------------------------------ #
#  API — METRICS
# ------------------------------------------------------------------ #
@ml_bp.route('/api/ml/metrics')
@login_required
@role_required(['SA', 'DA', 'DR'])
def api_metrics():
    from app.services.ml_service import get_all_model_performances, csv_status
    return jsonify({
        'performances': get_all_model_performances(),
        'csv_status': csv_status(),
    })
