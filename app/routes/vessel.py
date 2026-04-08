from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.services.auth_service import role_required
from app.extensions import db
from app.data_manager.vessel_data import VesselData
from app.data_manager.audit_data import AuditData

vessel_bp = Blueprint('vessel', __name__)


@vessel_bp.route('/vessels')
@login_required
@role_required(['SA', 'DE', 'DA', 'DR'])
def schedule():
    vessels = VesselData.get_all_list()
    timeline = VesselData.get_schedule_for_timeline(days_back=7, days_ahead=30)
    return render_template('vessel/schedule.html', vessels=vessels, timeline=timeline)


@vessel_bp.route('/vessels/new', methods=['GET', 'POST'])
@login_required
@role_required(['SA', 'DE', 'DA'])
def new_vessel():
    if request.method == 'POST':
        vessel_name = request.form.get('vessel_name', '').strip()
        voyage_number = request.form.get('voyage_number', '').strip()
        eta_str = request.form.get('eta', '').strip()
        etd_str = request.form.get('etd', '').strip()

        if not vessel_name or not voyage_number or not eta_str:
            flash('Nama kapal, voyage number, dan ETA wajib diisi.', 'danger')
            return render_template('vessel/form.html', vessel=None)

        # Cek duplikat
        if VesselData.get_by_voyage(vessel_name, voyage_number):
            flash(f'Vessel {vessel_name} voyage {voyage_number} sudah ada.', 'danger')
            return render_template('vessel/form.html', vessel=None)

        try:
            eta = datetime.strptime(eta_str, '%Y-%m-%dT%H:%M')
            etd = datetime.strptime(etd_str, '%Y-%m-%dT%H:%M') if etd_str else None
        except ValueError:
            flash('Format tanggal tidak valid.', 'danger')
            return render_template('vessel/form.html', vessel=None)

        vessel, error = VesselData.create(
            vessel_name=vessel_name,
            voyage_number=voyage_number,
            eta=eta,
            etd=etd,
            imo_number=request.form.get('imo_number', '').strip() or None,
            vessel_type=request.form.get('vessel_type', '').strip() or None,
            capacity_teu=request.form.get('capacity_teu', type=int),
            berth_number=request.form.get('berth_number', '').strip() or None,
            containers_to_load=request.form.get('containers_to_load', 0, type=int),
            containers_to_discharge=request.form.get('containers_to_discharge', 0, type=int),
            notes=request.form.get('notes', '').strip() or None,
        )
        if error:
            flash(error, 'danger')
            return render_template('vessel/form.html', vessel=None)

        AuditData.log(
            user_id=current_user.id,
            action='CREATE',
            table_name='vessels',
            record_id=vessel.id,
            new_values={'info': f'Vessel {vessel.vessel_name} {vessel.voyage_number} dibuat'}
        )
        db.session.commit()
        flash(f'Vessel {vessel.vessel_name} berhasil ditambahkan.', 'success')
        return redirect(url_for('vessel.schedule'))

    return render_template('vessel/form.html', vessel=None)


@vessel_bp.route('/vessels/<int:vessel_id>')
@login_required
@role_required(['SA', 'DE', 'DA', 'DR'])
def detail(vessel_id):
    vessel = VesselData.get_by_id(vessel_id)
    if not vessel:
        flash('Vessel tidak ditemukan.', 'danger')
        return redirect(url_for('vessel.schedule'))

    linked_containers = VesselData.get_containers_for_vessel(vessel_id)
    return render_template('vessel/detail.html', vessel=vessel,
                           linked_containers=linked_containers)


@vessel_bp.route('/vessels/<int:vessel_id>/edit', methods=['GET', 'POST'])
@login_required
@role_required(['SA', 'DE', 'DA'])
def edit_vessel(vessel_id):
    vessel = VesselData.get_by_id(vessel_id)
    if not vessel:
        flash('Vessel tidak ditemukan.', 'danger')
        return redirect(url_for('vessel.schedule'))

    if request.method == 'POST':
        eta_str = request.form.get('eta', '').strip()
        etd_str = request.form.get('etd', '').strip()
        try:
            eta = datetime.strptime(eta_str, '%Y-%m-%dT%H:%M') if eta_str else vessel.eta
            etd = datetime.strptime(etd_str, '%Y-%m-%dT%H:%M') if etd_str else None
        except ValueError:
            flash('Format tanggal tidak valid.', 'danger')
            return render_template('vessel/form.html', vessel=vessel)

        vessel.eta = eta
        vessel.etd = etd
        vessel.imo_number = request.form.get('imo_number', '').strip() or None
        vessel.vessel_type = request.form.get('vessel_type', '').strip() or None
        vessel.capacity_teu = request.form.get('capacity_teu', type=int)
        vessel.berth_number = request.form.get('berth_number', '').strip() or None
        vessel.containers_to_load = request.form.get('containers_to_load', 0, type=int)
        vessel.containers_to_discharge = request.form.get('containers_to_discharge', 0, type=int)
        vessel.notes = request.form.get('notes', '').strip() or None
        vessel.updated_at = datetime.utcnow()

        try:
            AuditData.log(
                user_id=current_user.id,
                action='UPDATE',
                table_name='vessels',
                record_id=vessel.id,
                new_values={'info': f'Vessel {vessel.vessel_name} {vessel.voyage_number} diupdate'}
            )
            db.session.commit()
            flash('Data vessel berhasil diperbarui.', 'success')
        except Exception as e:
            db.session.rollback()
            import logging
            logging.getLogger(__name__).error(f"Edit vessel error: {e}", exc_info=True)
            flash('Terjadi kesalahan saat menyimpan data.', 'danger')
            return render_template('vessel/form.html', vessel=vessel)
        return redirect(url_for('vessel.detail', vessel_id=vessel.id))

    return render_template('vessel/form.html', vessel=vessel)


@vessel_bp.route('/vessels/<int:vessel_id>/status', methods=['POST'])
@login_required
@role_required(['SA', 'DE', 'DA'])
def update_status(vessel_id):
    vessel = VesselData.get_by_id(vessel_id)
    if not vessel:
        flash('Vessel tidak ditemukan.', 'danger')
        return redirect(url_for('vessel.schedule'))

    new_status = request.form.get('status', '').strip()
    updated, error = VesselData.update_status(vessel_id, new_status)
    if error:
        flash(f'Gagal update status: {error}', 'danger')
    else:
        AuditData.log(
            user_id=current_user.id,
            action='UPDATE',
            table_name='vessels',
            record_id=vessel_id,
            new_values={'status': new_status, 'info': f'Status vessel {vessel.vessel_name} diubah ke {new_status}'}
        )
        db.session.commit()
        flash(f'Status vessel diperbarui ke {new_status}.', 'success')

    return redirect(url_for('vessel.detail', vessel_id=vessel_id))
