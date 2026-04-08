import os
from datetime import date, datetime
from flask import (Blueprint, render_template, request, redirect,
                   url_for, flash, send_file)
from flask_login import login_required, current_user
from app.services.auth_service import role_required
from app.services.report_service import ReportService
from app.data_manager.report_data import ReportData

report_bp = Blueprint('report', __name__)


def _reports_dir():
    from flask import current_app
    base = os.path.join(current_app.root_path, '..', 'reports')
    os.makedirs(base, exist_ok=True)
    return os.path.abspath(base)


def _list_report_files():
    """Daftar file report yang sudah dibuat, diurutkan terbaru dulu."""
    rdir = _reports_dir()
    files = []
    try:
        for f in sorted(os.listdir(rdir), reverse=True):
            full = os.path.join(rdir, f)
            if os.path.isfile(full):
                stat = os.stat(full)
                files.append({
                    'filename': f,
                    'size_kb': round(stat.st_size / 1024, 1),
                    'created': datetime.fromtimestamp(stat.st_mtime).strftime('%d %b %Y %H:%M')
                })
    except Exception:
        pass
    return files


@report_bp.route('/reports')
@login_required
@role_required(['SA', 'DA', 'DR'])
def generator():
    vessels = ReportData.get_all_vessels()
    today = date.today().isoformat()
    return render_template('report/generator.html',
                           vessels=vessels,
                           today=today)


@report_bp.route('/reports/generate', methods=['POST'])
@login_required
@role_required(['SA', 'DA', 'DR'])
def generate():
    report_type = request.form.get('report_type', '')
    fmt = request.form.get('format', 'pdf')

    try:
        path, fname = None, None

        if report_type == 'daily':
            report_date = request.form.get('report_date', date.today().isoformat())
            path, fname = ReportService.generate_daily_report(report_date, fmt)

        elif report_type == 'yard':
            path, fname = ReportService.generate_yard_report(fmt)

        elif report_type == 'dwell':
            start = request.form.get('start_date', date.today().isoformat())
            end = request.form.get('end_date', date.today().isoformat())
            path, fname = ReportService.generate_dwell_time_report(start, end, fmt)

        elif report_type == 'vessel':
            vessel_id = request.form.get('vessel_id', type=int)
            if not vessel_id:
                flash('Pilih kapal terlebih dahulu.', 'danger')
                return redirect(url_for('report.generator'))
            path, fname = ReportService.generate_vessel_report(vessel_id, fmt)

        elif report_type == 'throughput':
            month = request.form.get('month', date.today().month)
            year = request.form.get('year', date.today().year)
            path, fname = ReportService.generate_throughput_report(month, year, fmt)

        else:
            flash('Jenis laporan tidak valid.', 'danger')
            return redirect(url_for('report.generator'))

        if path and fname:
            mime = 'application/pdf' if fmt == 'pdf' else \
                'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            return send_file(path, as_attachment=True, download_name=fname, mimetype=mime)

        flash('Gagal generate report.', 'danger')

    except ImportError as e:
        flash(f'Library tidak tersedia: {e}. Jalankan: pip install reportlab openpyxl', 'warning')
    except Exception as e:
        flash(f'Error saat generate report: {str(e)}', 'danger')

    return redirect(url_for('report.generator'))


@report_bp.route('/reports/history')
@login_required
@role_required(['SA', 'DA', 'DR'])
def history():
    files = _list_report_files()
    return render_template('report/history.html', files=files)


@report_bp.route('/reports/download/<path:filename>')
@login_required
@role_required(['SA', 'DA', 'DR'])
def download_report(filename):
    rdir = _reports_dir()
    # Sanitasi: hanya boleh nama file, tidak path traversal
    safe_name = os.path.basename(filename)
    full_path = os.path.join(rdir, safe_name)
    if not os.path.exists(full_path):
        flash('File tidak ditemukan.', 'danger')
        return redirect(url_for('report.history'))

    if safe_name.endswith('.pdf'):
        mime = 'application/pdf'
    else:
        mime = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

    return send_file(full_path, as_attachment=True, download_name=safe_name, mimetype=mime)
