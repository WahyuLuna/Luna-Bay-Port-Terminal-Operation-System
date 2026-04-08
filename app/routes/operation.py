from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.services.auth_service import role_required
from app.services.operation_service import OperationService
from app.data_manager.container_data import ContainerData
from app.data_manager.yard_data import YardData
from app.data_manager.vessel_data import VesselData
from app.data_manager.operation_data import OperationData

operation_bp = Blueprint('operation', __name__)


@operation_bp.route('/operations/gate-in', methods=['GET', 'POST'])
@login_required
@role_required(['SA', 'DE'])
def gate_in():
    blocks = YardData.get_all_blocks()
    recent_ops = OperationData.get_recent_by_type('GATE_IN', limit=10)
    stats = {
        'gate_in_today': OperationData.get_today_count('GATE_IN'),
        'in_yard': ContainerData.get_count_by_status().get('IY', 0),
        'yard_occupancy': YardData.get_occupancy_ratio()
    }

    if request.method == 'POST':
        iso_code = request.form.get('iso_code', '').strip().upper()
        if not iso_code:
            flash('ISO code kontainer wajib diisi.', 'danger')
            return render_template('operation/gate_in.html',
                                   blocks=blocks, recent_ops=recent_ops, stats=stats,
                                   form_data=request.form)

        # Susun target posisi dari field form
        to_block = request.form.get('to_block', '').strip()
        to_slot = request.form.get('to_slot', '').strip()
        to_row = request.form.get('to_row', '').strip()
        to_tier = request.form.get('to_tier', '').strip()

        if to_block and to_slot and to_row and to_tier:
            target_position = f"{to_block}-{int(to_slot):02d}-{int(to_row):02d}-{to_tier}"
        else:
            target_position = None  # Auto-suggest

        # Data kontainer baru (untuk registrasi jika belum ada)
        container_data = {
            'container_type': request.form.get('container_type', 'DRY'),
            'size': request.form.get('size', '20FT'),
            'weight_kg': request.form.get('weight_kg', 0),
            'shipper': request.form.get('shipper', ''),
            'consignee': request.form.get('consignee', ''),
            'notes': request.form.get('notes', ''),
        }

        force_weight = request.form.get('force_weight', 'false') == 'true'

        operation, error, warnings = OperationService.process_gate_in(
            iso_code=iso_code,
            target_position=target_position,
            user_id=current_user.id,
            container_data=container_data,
            force_weight=force_weight,
        )

        if error:
            flash(f'Gate In gagal: {error}', 'danger')
            return render_template('operation/gate_in.html',
                                   blocks=blocks, recent_ops=recent_ops, stats=stats,
                                   form_data=request.form)

        # Jika ada warnings berat dan belum dikonfirmasi, kirim kembali form dengan warning
        if warnings and not force_weight:
            return render_template('operation/gate_in.html',
                                   blocks=blocks, recent_ops=recent_ops, stats=stats,
                                   form_data=request.form,
                                   weight_warnings=warnings)

        container = ContainerData.get_by_id(operation.container_id)
        flash(
            f'Gate In berhasil! Kontainer {container.iso_code} '
            f'ditempatkan di {container.coordinate}.',
            'success'
        )
        return redirect(url_for('operation.gate_in'))

    return render_template('operation/gate_in.html',
                           blocks=blocks, recent_ops=recent_ops, stats=stats,
                           form_data=None)


@operation_bp.route('/operations/gate-out', methods=['GET', 'POST'])
@login_required
@role_required(['SA', 'DE'])
def gate_out():
    if request.method == 'POST':
        container_id = request.form.get('container_id', '').strip()
        if not container_id:
            flash('Pilih kontainer yang akan di-gate-out.', 'danger')
            return redirect(url_for('operation.gate_out'))

        try:
            container_id = int(container_id)
        except ValueError:
            flash('ID kontainer tidak valid.', 'danger')
            return redirect(url_for('operation.gate_out'))

        container = ContainerData.get_by_id(container_id)
        iso_code = container.iso_code if container else f"#{container_id}"

        operation, error = OperationService.process_gate_out(
            container_id=container_id,
            user_id=current_user.id,
        )

        if error:
            flash(f'Gate Out gagal: {error}', 'danger')
            return redirect(url_for('operation.gate_out'))

        flash(
            f'Gate Out berhasil! Kontainer {iso_code} telah keluar dari pelabuhan.',
            'success'
        )
        return redirect(url_for('operation.gate_out'))

    containers = ContainerData.get_by_status('IY')
    recent_ops = OperationData.get_recent_by_type('GATE_OUT', limit=10)
    return render_template('operation/gate_out.html',
                           containers=containers, recent_ops=recent_ops)


@operation_bp.route('/operations/loading', methods=['GET', 'POST'])
@login_required
@role_required(['SA', 'DE'])
def loading():
    if request.method == 'POST':
        container_id = request.form.get('container_id', '').strip()
        vessel_id = request.form.get('vessel_id', '').strip()

        if not container_id:
            flash('Pilih kontainer yang akan dimuat.', 'danger')
            return redirect(url_for('operation.loading'))
        if not vessel_id:
            flash('Pilih vessel tujuan.', 'danger')
            return redirect(url_for('operation.loading'))

        try:
            container_id = int(container_id)
            vessel_id = int(vessel_id)
        except ValueError:
            flash('ID kontainer atau vessel tidak valid.', 'danger')
            return redirect(url_for('operation.loading'))

        container = ContainerData.get_by_id(container_id)
        iso_code = container.iso_code if container else f"#{container_id}"

        operation, error = OperationService.process_loading(
            container_id=container_id,
            vessel_id=vessel_id,
            user_id=current_user.id,
        )

        if error:
            flash(f'Loading gagal: {error}', 'danger')
            return redirect(url_for('operation.loading'))

        flash(
            f'Loading berhasil! Kontainer {iso_code} telah dimuat ke kapal.',
            'success'
        )
        return redirect(url_for('operation.loading'))

    containers = ContainerData.get_by_status('IY')
    vessels = VesselData.get_active_vessels()
    recent_ops = OperationData.get_recent_by_type('LOADING', limit=10)
    return render_template('operation/loading.html',
                           containers=containers, vessels=vessels, recent_ops=recent_ops)


@operation_bp.route('/operations/discharging', methods=['GET', 'POST'])
@login_required
@role_required(['SA', 'DE'])
def discharging():
    if request.method == 'POST':
        vessel_id = request.form.get('vessel_id', '').strip()
        iso_code = request.form.get('iso_code', '').strip().upper()

        if not vessel_id:
            flash('Pilih vessel sumber.', 'danger')
            return redirect(url_for('operation.discharging'))
        if not iso_code:
            flash('ISO code kontainer wajib diisi.', 'danger')
            return redirect(url_for('operation.discharging'))

        try:
            vessel_id = int(vessel_id)
        except ValueError:
            flash('ID vessel tidak valid.', 'danger')
            return redirect(url_for('operation.discharging'))

        to_block = request.form.get('to_block', '').strip()
        to_slot = request.form.get('to_slot', '').strip()
        to_row = request.form.get('to_row', '').strip()
        to_tier = request.form.get('to_tier', '').strip()

        if to_block and to_slot and to_row and to_tier:
            target_position = f"{to_block}-{int(to_slot):02d}-{int(to_row):02d}-{to_tier}"
        else:
            target_position = None

        container_data = {
            'container_type': request.form.get('container_type', 'DRY'),
            'size': request.form.get('size', '20FT'),
            'weight_kg': request.form.get('weight_kg', 0),
            'shipper': request.form.get('shipper', ''),
            'consignee': request.form.get('consignee', ''),
            'notes': request.form.get('notes', ''),
        }

        operation, error = OperationService.process_discharging(
            vessel_id=vessel_id,
            iso_code=iso_code,
            target_position=target_position,
            user_id=current_user.id,
            container_data=container_data,
        )

        if error:
            flash(f'Discharging gagal: {error}', 'danger')
            return redirect(url_for('operation.discharging'))

        container = ContainerData.get_by_id(operation.container_id)
        flash(
            f'Discharging berhasil! Kontainer {iso_code} '
            f'ditempatkan di {container.coordinate}.',
            'success'
        )
        return redirect(url_for('operation.discharging'))

    blocks = YardData.get_all_blocks()
    vessels = VesselData.get_active_vessels()
    recent_ops = OperationData.get_recent_by_type('DISCHARGING', limit=10)
    return render_template('operation/discharging.html',
                           blocks=blocks, vessels=vessels, recent_ops=recent_ops)


@operation_bp.route('/operations/yard-move', methods=['GET', 'POST'])
@login_required
@role_required(['SA', 'DE'])
def yard_move():
    if request.method == 'POST':
        container_id = request.form.get('container_id', '').strip()

        if not container_id:
            flash('Pilih kontainer yang akan dipindahkan.', 'danger')
            return redirect(url_for('operation.yard_move'))

        try:
            container_id = int(container_id)
        except ValueError:
            flash('ID kontainer tidak valid.', 'danger')
            return redirect(url_for('operation.yard_move'))

        to_block = request.form.get('to_block', '').strip()
        to_slot = request.form.get('to_slot', '').strip()
        to_row = request.form.get('to_row', '').strip()
        to_tier = request.form.get('to_tier', '').strip()

        if not (to_block and to_slot and to_row and to_tier):
            flash('Posisi tujuan (blok, slot, row, tier) wajib diisi.', 'danger')
            return redirect(url_for('operation.yard_move'))

        new_position = f"{to_block}-{int(to_slot):02d}-{int(to_row):02d}-{to_tier}"

        container = ContainerData.get_by_id(container_id)
        iso_code = container.iso_code if container else f"#{container_id}"

        operation, error = OperationService.process_yard_move(
            container_id=container_id,
            new_position=new_position,
            user_id=current_user.id,
        )

        if error:
            flash(f'Yard Move gagal: {error}', 'danger')
            return redirect(url_for('operation.yard_move'))

        container = ContainerData.get_by_id(container_id)
        flash(
            f'Yard Move berhasil! Kontainer {iso_code} '
            f'dipindahkan ke {container.coordinate}.',
            'success'
        )
        return redirect(url_for('operation.yard_move'))

    containers = ContainerData.get_by_status('IY')
    blocks = YardData.get_all_blocks()
    recent_ops = OperationData.get_recent_by_type('YARD_MOVE', limit=10)
    return render_template('operation/yard_move.html',
                           containers=containers, blocks=blocks, recent_ops=recent_ops)


# --- API endpoint for container search (used by gate-in form) ---
@operation_bp.route('/api/container/search')
@login_required
def api_container_search():
    iso = request.args.get('iso', '').strip().upper()
    if not iso:
        return jsonify({'found': False})

    container = ContainerData.get_by_iso(iso)
    if container:
        return jsonify({
            'found': True,
            'id': container.id,
            'iso_code': container.iso_code,
            'container_type': container.container_type,
            'size': container.size,
            'weight_kg': float(container.weight_kg),
            'status': container.status,
            'status_label': container.status_label,
            'coordinate': container.coordinate
        })
    return jsonify({'found': False})


# --- API endpoint for pre-submit placement validation (warnings only) ---
@operation_bp.route('/api/yard/validate-placement')
@login_required
def api_validate_placement():
    """
    Validasi penempatan sebelum submit form gate-in.
    Mengembalikan errors (hard) dan warnings (soft/bisa diabaikan).
    Query params: block, slot, row, tier, container_id (opsional, untuk cek berat)
    """
    from app.services.yard_service import YardService

    block_code = request.args.get('block', '').strip().upper()
    slot = request.args.get('slot', '').strip()
    row = request.args.get('row', '').strip()
    tier = request.args.get('tier', '').strip()
    container_id = request.args.get('container_id', '').strip()
    iso_code = request.args.get('iso_code', '').strip().upper()

    if not (block_code and slot and row and tier):
        return jsonify({'valid': True, 'errors': [], 'warnings': []})

    try:
        slot = int(slot)
        row = int(row)
        tier = int(tier)
    except ValueError:
        return jsonify({'valid': True, 'errors': [], 'warnings': []})

    # Ambil atau buat dummy container untuk validasi
    container = None
    if container_id:
        try:
            container = ContainerData.get_by_id(int(container_id))
        except ValueError:
            pass
    if not container and iso_code:
        container = ContainerData.get_by_iso(iso_code)

    if not container:
        # Tanpa data container, hanya bisa cek occupancy dan floating
        block = YardData.get_block_by_code(block_code)
        if not block:
            return jsonify({'valid': False, 'errors': [f"Blok '{block_code}' tidak ditemukan"], 'warnings': []})

        result = {'valid': True, 'errors': [], 'warnings': []}
        target = YardData.get_slot(block.id, slot, row, tier)
        if target and target.is_occupied:
            iso = target.container.iso_code if target.container else 'unknown'
            result['errors'].append(f"Posisi sudah terisi oleh kontainer {iso}")
            result['valid'] = False
        if tier > 1:
            below = YardData.get_slot(block.id, slot, row, tier - 1)
            if not below or not below.is_occupied:
                result['errors'].append(f"Tier {tier - 1} di bawah belum terisi (floating)")
                result['valid'] = False
        return jsonify(result)

    valid, errors, warnings = YardService.validate_placement(
        block_code, slot, row, tier, container, force_weight=False
    )

    return jsonify({
        'valid': len(errors) == 0,
        'errors': errors,
        'warnings': warnings,
        'has_weight_warning': len(warnings) > 0 and len(errors) == 0,
    })


# --- API endpoint for yard slot status check ---
@operation_bp.route('/api/yard/slot-status')
@login_required
def api_slot_status():
    """
    Cek status slot yard: apakah terisi, dan apakah tier bawah terisi.
    Query params: block, slot, row, tier
    """
    block_code = request.args.get('block', '').strip().upper()
    slot = request.args.get('slot', '').strip()
    row = request.args.get('row', '').strip()
    tier = request.args.get('tier', '').strip()

    if not (block_code and slot and row and tier):
        return jsonify({'valid_params': False})

    try:
        slot = int(slot)
        row = int(row)
        tier = int(tier)
    except ValueError:
        return jsonify({'valid_params': False})

    block = YardData.get_block_by_code(block_code)
    if not block:
        return jsonify({'valid_params': False, 'message': f"Blok '{block_code}' tidak ditemukan"})

    result = {'valid_params': True, 'block': block_code, 'slot': slot, 'row': row, 'tier': tier}

    # Cek slot target
    target_slot = YardData.get_slot(block.id, slot, row, tier)
    if target_slot and target_slot.is_occupied:
        iso = target_slot.container.iso_code if target_slot.container else 'unknown'
        result['occupied'] = True
        result['occupied_by'] = iso
        result['message'] = f"Slot sudah terisi oleh kontainer {iso}"
    else:
        result['occupied'] = False

    # Cek apakah tier di bawah terisi (jika tier > 1)
    if tier > 1:
        below_slot = YardData.get_slot(block.id, slot, row, tier - 1)
        if below_slot and below_slot.is_occupied:
            below_iso = below_slot.container.iso_code if below_slot.container else 'unknown'
            result['below_occupied'] = True
            result['below_container'] = below_iso
        else:
            result['below_occupied'] = False
            result['below_warning'] = f"Tier {tier - 1} di bawah belum terisi - kontainer akan melayang (floating)"
    else:
        result['below_occupied'] = True  # tier 1 tidak perlu cek bawah

    return jsonify(result)
