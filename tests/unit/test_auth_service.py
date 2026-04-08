"""Unit tests for AuthService — authentication, validation, safe URL."""
from app.services.auth_service import AuthService


class TestAuthenticate:

    def test_login_success(self, app):
        with app.app_context():
            from app.extensions import db
            from app.models.user import User
            user = User(
                username='authtest',
                email='authtest@example.com',
                full_name='Auth Test',
                role='DE',
                is_active=True
            )
            user.set_password('TestPass1')
            db.session.add(user)
            db.session.flush()

            result = AuthService.authenticate('authtest', 'TestPass1')
            assert result is not None
            assert result.username == 'authtest'

    def test_login_wrong_password(self, app, sample_user):
        with app.app_context():
            result = AuthService.authenticate('testuser', 'wrongpass')
            assert result is None

    def test_login_nonexistent_user(self, app):
        with app.app_context():
            result = AuthService.authenticate('nobody', 'pass')
            assert result is None

    def test_login_inactive_user(self, app, inactive_user):
        with app.app_context():
            result = AuthService.authenticate('inactive', 'TestPass1')
            assert result is None


class TestCreateUser:

    def test_create_user_success(self, app):
        with app.app_context():
            user, error = AuthService.create_user(
                'newuser', 'new@example.com', 'StrongPass1', 'New User'
            )
            assert user is not None
            assert error is None
            assert user.username == 'newuser'

    def test_create_user_weak_password(self, app):
        with app.app_context():
            user, error = AuthService.create_user(
                'weak', 'weak@example.com', 'short', 'Weak User'
            )
            assert user is None
            assert 'minimal 8' in error

    def test_create_user_no_uppercase(self, app):
        with app.app_context():
            user, error = AuthService.create_user(
                'noup', 'noup@example.com', 'nouppercase1', 'No Upper'
            )
            assert user is None
            assert 'huruf besar' in error

    def test_create_user_no_digit(self, app):
        with app.app_context():
            user, error = AuthService.create_user(
                'nodig', 'nodig@example.com', 'NoDigitHere', 'No Digit'
            )
            assert user is None
            assert 'angka' in error

    def test_create_user_invalid_email(self, app):
        with app.app_context():
            user, error = AuthService.create_user(
                'bademail', 'notanemail', 'GoodPass1', 'Bad Email'
            )
            assert user is None
            assert 'email' in error.lower()


class TestIsSafeUrl:

    def test_safe_internal_url(self, app):
        with app.app_context():
            with app.test_request_context('http://localhost/login'):
                from app.routes.auth import is_safe_url
                assert is_safe_url('/dashboard') is True

    def test_unsafe_external_url(self, app):
        with app.app_context():
            with app.test_request_context('http://localhost/login'):
                from app.routes.auth import is_safe_url
                assert is_safe_url('https://evil.com') is False

    def test_unsafe_protocol_relative(self, app):
        with app.app_context():
            with app.test_request_context('http://localhost/login'):
                from app.routes.auth import is_safe_url
                assert is_safe_url('//evil.com') is False
