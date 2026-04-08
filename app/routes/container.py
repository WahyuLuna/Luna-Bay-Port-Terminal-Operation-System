from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.services.auth_service import role_required
from app.data_manager.container_data import ContainerData
from app.data_manager.operation_data import OperationData
from app.extensions import db
from app.models.container import Container

container_bp = Blueprint('container', __name__)


@container_bp.route('/containers')
@login_required
@role_required(['SA', 'DE', 'DA', 'DR'])
def list():
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', None)
    container_type = request.args.get('type', None)
    size = request.args.get('size', None)
    iso = request.args.get('iso', '').strip().upper() or None

    containers = ContainerData.get_all(
        page=page, per_page=20,
        status=status,
        container_type=container_type,
        size=size,
        iso=iso
    )
    return render_template('container/list.html',
                           containers=containers,
                           current_status=status,
                           current_type=container_type,
                           current_size=size,
                           current_iso=iso)


@container_bp.route('/containers/new', methods=['GET', 'POST'])
@login_required
@role_required(['SA', 'DE'])
def create():
    if request.method == 'POST':
        iso_code = request.form.get('iso_code', '').strip().upper()
        container_type = request.form.get('container_type', 'DRY')
        size = request.form.get('size', '20FT')
        weight_kg = request.form.get('weight_kg', 0, type=float)
        seal_number = (request.form.get('seal_number', '').strip() or None)
        shipper = (request.form.get('shipper', '').strip()[:200] or None)
        consignee = (request.form.get('consignee', '').strip()[:200] or None)
        cargo_desc = (request.form.get('cargo_desc', '').strip()[:500] or None)
        notes = (request.form.get('notes', '').strip()[:500] or None)

        # Validate ISO code format
        import re
        if not re.match(r'^[A-Z]{4}[0-9]{7}$', iso_code):
            flash('Format ISO Code tidak valid. Harus 4 huruf + 7 digit.', 'danger')
            return render_template('container/form.html', container=None)

        # Check duplicate
        if ContainerData.get_by_iso(iso_code):
            flash(f'ISO Code {iso_code} sudah terdaftar.', 'danger')
            return render_template('container/form.html', container=None)

        container = Container(
            iso_code=iso_code,
            container_type=container_type,
            size=size,
            weight_kg=weight_kg,
            teu=2 if size == '40FT' else 1,
            seal_number=seal_number,
            shipper=shipper,
            consignee=consignee,
            cargo_desc=cargo_desc,
            notes=notes,
            status='GI',
            created_by=current_user.id
        )
        db.session.add(container)
        db.session.commit()

        flash(f'Kontainer {iso_code} berhasil didaftarkan.', 'success')
        return redirect(url_for('container.detail', id=container.id))

    return render_template('container/form.html', container=None)


@container_bp.route('/containers/<int:id>')
@login_required
@role_required(['SA', 'DE', 'DA', 'DR'])
def detail(id):
    container = ContainerData.get_by_id(id)
    if not container:
        flash('Kontainer tidak ditemukan.', 'danger')
        return redirect(url_for('container.list'))

    operations = OperationData.get_by_container(id)
    return render_template('container/detail.html',
                           container=container,
                           operations=operations)


@container_bp.route('/containers/<int:id>/edit', methods=['GET', 'POST'])
@login_required
@role_required(['SA', 'DE'])
def edit(id):
    container = ContainerData.get_by_id(id)
    if not container:
        flash('Kontainer tidak ditemukan.', 'danger')
        return redirect(url_for('container.list'))

    if request.method == 'POST':
        container.container_type = request.form.get('container_type', container.container_type)
        container.size = request.form.get('size', container.size)
        container.weight_kg = request.form.get('weight_kg', container.weight_kg, type=float)
        container.teu = 2 if container.size == '40FT' else 1
        container.seal_number = (request.form.get('seal_number', '').strip() or None)
        container.shipper = (request.form.get('shipper', '').strip()[:200] or None)
        container.consignee = (request.form.get('consignee', '').strip()[:200] or None)
        container.cargo_desc = (request.form.get('cargo_desc', '').strip()[:500] or None)
        container.notes = (request.form.get('notes', '').strip()[:500] or None)

        db.session.commit()
        flash(f'Kontainer {container.iso_code} berhasil diperbarui.', 'success')
        return redirect(url_for('container.detail', id=container.id))

    return render_template('container/form.html', container=container)


@container_bp.route('/api/containers/search')
@login_required
@role_required(['SA', 'DE', 'DA', 'DR'])
def api_search():
    q = request.args.get('q', '').strip()
    if len(q) < 2:
        return jsonify([])
    results = ContainerData.search(q)
    return jsonify([
        {'id': c.id, 'iso_code': c.iso_code, 'status': c.status_label}
        for c in results[:20]
    ])
