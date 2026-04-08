from flask import Flask, render_template
from app.config import config
from app.extensions import db, login_manager, migrate, csrf, limiter, cache


def create_app(config_name='default'):
    app = Flask(__name__)
    app.config.from_object(config[config_name])

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    limiter.init_app(app)
    cache.init_app(app)

    # HTTPS enforcement untuk production
    if config_name == 'production':
        from flask_talisman import Talisman
        Talisman(app,
                 force_https=True,
                 strict_transport_security=True,
                 strict_transport_security_max_age=31536000,
                 content_security_policy=False)

    # User loader
    from app.models.user import User

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # Register blueprints
    from app.routes.auth import auth_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.container import container_bp
    from app.routes.operation import operation_bp
    from app.routes.yard import yard_bp
    from app.routes.operator import operator_bp
    from app.routes.document import document_bp
    from app.routes.report import report_bp
    from app.routes.admin import admin_bp
    from app.routes.vessel import vessel_bp
    from app.routes.ml import ml_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(container_bp)
    app.register_blueprint(operation_bp)
    app.register_blueprint(yard_bp)
    app.register_blueprint(operator_bp)
    app.register_blueprint(document_bp)
    app.register_blueprint(report_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(vessel_bp)
    app.register_blueprint(ml_bp)

    # Error handlers
    @app.errorhandler(403)
    def forbidden(e):
        return render_template('error/403.html'), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template('error/404.html'), 404

    return app
