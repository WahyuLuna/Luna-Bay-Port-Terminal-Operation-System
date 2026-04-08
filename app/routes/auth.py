from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from app.services.auth_service import AuthService
from app.data_manager.audit_data import AuditData
from datetime import datetime
from app.extensions import db, limiter
from urllib.parse import urlparse, urljoin


def is_safe_url(target):
    """Validasi bahwa redirect URL adalah URL internal (mencegah Open Redirect)."""
    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))
    return (
        test_url.scheme in ('http', 'https') and
        ref_url.netloc == test_url.netloc
    )

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/login', methods=['GET', 'POST'])
@limiter.limit("10 per minute", methods=["POST"])
def login():
    if current_user.is_authenticated:
        landing = AuthService.get_dashboard_for_role(current_user.role)
        return redirect(url_for(landing))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        user = AuthService.authenticate(username, password)
        if user:
            login_user(user)
            user.last_login = datetime.utcnow()

            AuditData.log(
                user_id=user.id,
                action='LOGIN',
                table_name='users',
                record_id=user.id,
                ip_address=request.remote_addr,
                user_agent=request.headers.get('User-Agent', '')[:300]
            )
            db.session.commit()

            next_page = request.args.get('next')
            if next_page and is_safe_url(next_page):
                return redirect(next_page)
            landing = AuthService.get_dashboard_for_role(user.role)
            return redirect(url_for(landing))
        else:
            flash('Username atau password salah.', 'danger')

    return render_template('auth/login.html')



@auth_bp.route('/logout')
@login_required
def logout():
    AuditData.log(
        user_id=current_user.id,
        action='LOGOUT',
        table_name='users',
        record_id=current_user.id,
        ip_address=request.remote_addr
    )
    db.session.commit()
    logout_user()
    flash('Anda telah logout.', 'info')
    return redirect(url_for('auth.login'))
