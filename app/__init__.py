from flask import Flask, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from config import Config

from .cli import register_cli
from .extensions import db, migrate


def create_app(config_object=Config):
    app = Flask(__name__)
    app.config.from_object(config_object)

    db.init_app(app)
    migrate.init_app(app, db)

    from .dashboard.routes import bp as dashboard_bp
    from .filter.routes import bp as filter_bp
    from .history.routes import bp as history_bp
    from .mapping.routes import bp as mapping_bp
    from .processing.routes import bp as processing_bp
    from .settings.routes import bp as settings_bp
    from .upload.routes import bp as upload_bp
    from .verification.routes import bp as verification_bp
    from .health import bp as health_bp

    for blueprint in (
        dashboard_bp,
        upload_bp,
        mapping_bp,
        processing_bp,
        history_bp,
        filter_bp,
        settings_bp,
        verification_bp,
        health_bp,
    ):
        app.register_blueprint(blueprint)

    register_cli(app)

    @app.errorhandler(413)
    def file_too_large(_error):
        message = "The upload exceeds the 100 MB file-size limit."
        if request.path.startswith("/api/"):
            return jsonify(error=message), 413
        return message, 413

    @app.errorhandler(SQLAlchemyError)
    def database_unavailable(_error):
        db.session.rollback()
        app.logger.exception("Database operation failed")
        message = "PostgreSQL is unavailable or not configured. Run: flask --app run.py doctor"
        if request.path.startswith("/api/") or request.path.startswith("/uploads") or request.path.startswith("/mapping"):
            return jsonify(error=message), 503
        return message, 503

    return app
