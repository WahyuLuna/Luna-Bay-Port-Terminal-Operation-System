import pytest
from app import create_app
from app.extensions import db as _db
from app.models.user import User


@pytest.fixture(scope='session')
def app():
    """Create application for testing."""
    app = create_app('testing')
    with app.app_context():
        _db.create_all()
        yield app
        _db.drop_all()


@pytest.fixture(autouse=True)
def session(app):
    """Roll back after each test for isolation."""
    with app.app_context():
        _db.session.begin_nested()
        yield _db.session
        _db.session.rollback()


@pytest.fixture
def client(app):
    """Flask test client."""
    return app.test_client()


@pytest.fixture
def sample_user(app):
    """Create a sample user for testing."""
    with app.app_context():
        user = User(
            username='testuser',
            email='test@example.com',
            full_name='Test User',
            role='DE',
            is_active=True
        )
        user.set_password('TestPass1')
        _db.session.add(user)
        _db.session.flush()
        return user


@pytest.fixture
def inactive_user(app):
    """Create an inactive user for testing."""
    with app.app_context():
        user = User(
            username='inactive',
            email='inactive@example.com',
            full_name='Inactive User',
            role='DE',
            is_active=False
        )
        user.set_password('TestPass1')
        _db.session.add(user)
        _db.session.flush()
        return user
