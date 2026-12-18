import os

from flask import Flask, g, jsonify
from sqlalchemy import text

from .config import Config
from .errors import register_error_handlers
from .extensions import cors, db, jwt, limiter, migrate
from .json_provider import AppJSONProvider


def create_app(config_object=None):
    app = Flask(__name__)
    app.config.from_object(config_object or Config)
    app.config.setdefault("FRONTEND_URL", os.getenv("FRONTEND_URL", "http://localhost:5173"))
    app.json = AppJSONProvider(app)
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env and add your Neon connection string.")

    if os.getenv("FLASK_ENV") == "production" and not app.config.get("TESTING"):
        for key in ("SECRET_KEY", "JWT_SECRET_KEY"):
            if len(app.config[key]) < 32 or app.config[key].startswith("dev-only"):
                raise RuntimeError(f"{key} must be a random value of at least 32 characters in production.")

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    limiter.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    from . import models  # noqa: F401  (register tables with SQLAlchemy / Alembic)
    from .routes import (admin, auth, deposit, invites, jobs, maintenance, notifications, portal, properties, rent,
                         reports, tenancies, tenants)
    for module in (auth, admin, properties, tenants, invites, tenancies, rent, maintenance, deposit, portal,
                   notifications, jobs, reports):
        app.register_blueprint(module.bp)

    register_error_handlers(app)
    _register_jwt_callbacks()
    _register_timing(app)

    @app.get("/api/health")
    def health():
        # Also wakes a sleeping Neon database; use this URL for uptime pings.
        db.session.execute(text("SELECT 1"))
        return jsonify({"status": "ok"})

    from .cli import register_cli
    register_cli(app)
    return app


def _register_timing(app):
    """Logs any request slower than one second with its database query count. If a page feels slow, the Flask
    window shows which request it was and whether it made many queries (a code problem) or few (a network problem)."""
    import time

    from flask import has_request_context
    from sqlalchemy import event

    with app.app_context():
        engine = db.engine

    @event.listens_for(engine, "before_cursor_execute")
    def _count(conn, cursor, statement, parameters, context, executemany):
        if has_request_context():
            g._query_count = getattr(g, "_query_count", 0) + 1

    @app.before_request
    def _start():
        g._started = time.perf_counter()

    @app.after_request
    def _finish(response):
        started = getattr(g, "_started", None)
        if started is not None:
            ms = (time.perf_counter() - started) * 1000
            if ms > 1000:
                app.logger.warning("Slow request: %s %s took %.0f ms with %d database queries",
                                   request_method(), request_path(), ms, getattr(g, "_query_count", 0))
        return response


def request_method():
    from flask import request
    return request.method


def request_path():
    from flask import request
    return request.path


def _register_jwt_callbacks():
    from .models import User

    @jwt.token_verification_loader
    def verify_token(_header, data):
        user = db.session.get(User, int(data["sub"]))
        ok = bool(user and user.is_active and user.token_version == data.get("tv"))
        if ok:
            g._verified_user = user  # keeps a strong reference, so roles_required does not reload it
        return ok

    @jwt.token_verification_failed_loader
    def verification_failed(_header, _data):
        return jsonify({"error": {"code": "unauthorized", "message": "Your session has ended. Please sign in again."}}), 401

    @jwt.expired_token_loader
    def expired(_header, _data):
        return jsonify({"error": {"code": "token_expired", "message": "Your session has expired."}}), 401

    @jwt.invalid_token_loader
    def invalid(_reason):
        return jsonify({"error": {"code": "unauthorized", "message": "Please sign in again."}}), 401

    @jwt.unauthorized_loader
    def missing(_reason):
        return jsonify({"error": {"code": "unauthorized", "message": "Please sign in to continue."}}), 401
