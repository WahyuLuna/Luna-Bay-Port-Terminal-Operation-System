import re
from functools import wraps
from flask import abort, flash, redirect, url_for
from flask_login import current_user
from app.extensions import db
from app.models.user import User
from app.data_manager.audit_data import AuditData

_EMAIL_RE = re.compile(r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$')


def role_required(allowed_roles):
    """Decorator to restrict access based on user role."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('auth.login'))
            if current_user.role not in allowed_roles:
                abort(403)
            return f(*args, **kwargs)
        return decorated_function
    return decorator


class AuthService:

    @staticmethod
    def create_user(username, email, password, full_name, role='DE'):
        if not _EMAIL_RE.match(email):
            return None, 'Format email tidak valid.'
        if len(password) < 8:
            return None, 'Password minimal 8 karakter.'
        if not re.search(r'[A-Z]', password) or not re.search(r'[0-9]', password):
            return None, 'Password harus mengandung minimal 1 huruf besar dan 1 angka.'
        if User.query.filter_by(username=username).first():
            return None, 'Username sudah digunakan'
        if User.query.filter_by(email=email).first():
            return None, 'Email sudah digunakan'

        user = User(
            username=username,
            email=email,
            full_name=full_name,
            role=role
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user, None

    @staticmethod
    def authenticate(username, password):
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password) and user.is_active:
            return user
        return None

    @staticmethod
    def get_dashboard_for_role(role):
        """Return the default landing page for a given role."""
        role_dashboards = {
            'SA': 'dashboard.main',
            'DE': 'container.list',
            'DA': 'dashboard.main',
            'OP': 'dashboard.main',
            'DR': 'dashboard.main',
        }
        return role_dashboards.get(role, 'dashboard.main')
