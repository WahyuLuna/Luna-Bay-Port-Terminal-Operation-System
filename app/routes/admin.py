import re
from datetime import datetime
from flask import Blueprint, render_template, request, flash, redirect, url_for
from flask_login import login_required
from app.services.auth_service import role_required, AuthService
from app.data_manager.audit_data import AuditData
from app.models.user import User
from app.extensions import db

admin_bp = Blueprint('admin', __name__)

AUDIT_ACTIONS = ['LOGIN', 'LOGOUT', 'CREATE', 'UPDATE', 'DELETE']
VALID_ROLES = ['SA', 'DE', 'DA', 'OP', 'DR']
_VALID_TABLE_PATTERN = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')


@admin_bp.route('/admin/audit-log')
@login_required
@role_required(['SA'])
def audit_log():
    page = request.args.get('page', 1, type=int)
    user_id = request.args.get('user_id', type=int) or None
    action = request.args.get('action') or None
    # Validasi whitelist untuk mencegah XSS melalui parameter table
    _raw_table = request.args.get('table') or None
    table_name = _raw_table if (_raw_table and _VALID_TABLE_PATTERN.match(_raw_table)) else None
    date_from_str = request.args.get('date_from') or None
    date_to_str = request.args.get('date_to') or None

    date_from = None
    date_to = None
    if date_from_str:
        try:
            date_from = datetime.strptime(date_from_str, '%Y-%m-%d')
        except ValueError:
            pass
    if date_to_str:
        try:
            date_to = datetime.strptime(date_to_str, '%Y-%m-%d').date()
        except ValueError:
            pass

    logs = AuditData.get_all(
        page=page, per_page=30,
        user_id=user_id,
        action=action,
        table_name=table_name,
        date_from=date_from,
        date_to=date_to
    )

    users = User.query.order_by(User.full_name).all()

    return render_template('admin/audit_log.html',
                           logs=logs,
                           users=users,
                           audit_actions=AUDIT_ACTIONS,
                           current_user_id=user_id,
                           current_action=action,
                           current_table=table_name,
                           current_date_from=date_from_str or '',
                           current_date_to=date_to_str or '')


ROLE_CHOICES = [
    ('SA', 'Super Admin'),
    ('DE', 'Data Entry'),
    ('DA', 'Data Analyst'),
    ('OP', 'Operator'),
    ('DR', 'Direktur'),
]


@admin_bp.route('/admin/users')
@login_required
@role_required(['SA'])
def user_list():
    users = User.query.order_by(User.full_name).all()
    return render_template('admin/user_list.html', users=users)


@admin_bp.route('/admin/users/add', methods=['GET', 'POST'])
@login_required
@role_required(['SA'])
def user_add():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        full_name = request.form.get('full_name', '').strip()
        role = request.form.get('role', 'DE')
        password = request.form.get('password', '').strip()

        if not all([username, email, full_name, password]):
            flash('Semua field wajib diisi.', 'danger')
            return render_template('admin/user_form.html', action='Tambah', role_choices=ROLE_CHOICES, form_data=request.form)

        user, error = AuthService.create_user(username, email, password, full_name, role)
        if error:
            flash(error, 'danger')
            return render_template('admin/user_form.html', action='Tambah', role_choices=ROLE_CHOICES, form_data=request.form)

        flash(f'User {username} berhasil ditambahkan.', 'success')
        return redirect(url_for('admin.user_list'))

    return render_template('admin/user_form.html', action='Tambah', role_choices=ROLE_CHOICES, form_data={})


@admin_bp.route('/admin/users/<int:user_id>/edit', methods=['GET', 'POST'])
@login_required
@role_required(['SA'])
def user_edit(user_id):
    user = User.query.get_or_404(user_id)

    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        role = request.form.get('role', user.role)
        is_active = request.form.get('is_active') == '1'
        new_password = request.form.get('password', '').strip()

        if not all([full_name, email]):
            flash('Nama dan email wajib diisi.', 'danger')
            return render_template('admin/user_form.html', action='Edit', role_choices=ROLE_CHOICES, form_data=request.form, user=user)

        if role not in VALID_ROLES:
            flash('Role tidak valid.', 'danger')
            return render_template('admin/user_form.html', action='Edit', role_choices=ROLE_CHOICES, form_data=request.form, user=user)

        existing_email = User.query.filter(User.email == email, User.id != user_id).first()
        if existing_email:
            flash('Email sudah digunakan oleh user lain.', 'danger')
            return render_template('admin/user_form.html', action='Edit', role_choices=ROLE_CHOICES, form_data=request.form, user=user)

        user.full_name = full_name
        user.email = email
        user.role = role
        user.is_active = is_active
        if new_password:
            user.set_password(new_password)

        db.session.commit()
        flash(f'User {user.username} berhasil diperbarui.', 'success')
        return redirect(url_for('admin.user_list'))

    return render_template('admin/user_form.html', action='Edit', role_choices=ROLE_CHOICES, form_data={}, user=user)


@admin_bp.route('/admin/users/<int:user_id>/toggle', methods=['POST'])
@login_required
@role_required(['SA'])
def user_toggle(user_id):
    from flask_login import current_user
    user = User.query.get_or_404(user_id)
    if user.role == 'SA':
        flash('Akun Super Admin tidak dapat dinonaktifkan.', 'danger')
        return redirect(url_for('admin.user_list'))
    if user.id == current_user.id:
        flash('Tidak dapat menonaktifkan akun sendiri.', 'danger')
        return redirect(url_for('admin.user_list'))
    user.is_active = not user.is_active
    db.session.commit()
    status = 'diaktifkan' if user.is_active else 'dinonaktifkan'
    flash(f'User {user.username} berhasil {status}.', 'success')
    return redirect(url_for('admin.user_list'))


@admin_bp.route('/admin/yard/verify')
@login_required
@role_required(['SA'])
def yard_verify():
    from app.services.yard_service import YardService
    inconsistencies = YardService.verify_yard_consistency()
    return render_template('admin/yard_verify.html', inconsistencies=inconsistencies)
