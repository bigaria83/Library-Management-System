"""Application factory."""
from __future__ import annotations

import os

from flask import Flask, render_template, send_from_directory

from config import config_by_name

from .extensions import csrf, db, login_manager, migrate


def create_app(config_name: str | None = None) -> Flask:
    config_name = config_name or os.environ.get("FLASK_CONFIG", "development")
    config_class = config_by_name.get(config_name, config_by_name["default"])
    app = Flask(
        __name__,
        instance_relative_config=True,
        static_folder=config_class.STATIC_FOLDER,
        static_url_path="/static",
    )
    app.config.from_object(config_class)

    # Make sure runtime directories exist before anything touches them.
    # Serverless filesystems may be read-only, so failures are tolerated.
    for directory in (app.instance_path, app.config["UPLOAD_FOLDER"]):
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError:  # pragma: no cover - read-only filesystem
            pass

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    # -- blueprints ---------------------------------------------------------
    from .admin import bp as admin_bp
    from .auth import bp as auth_bp
    from .librarian import bp as librarian_bp
    from .member import bp as member_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(member_bp)
    app.register_blueprint(librarian_bp)
    app.register_blueprint(admin_bp)

    # -- login --------------------------------------------------------------
    from .models import User

    @login_manager.user_loader
    def load_user(user_id: str):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    # -- template helpers ---------------------------------------------------
    from .utils import format_jdate, format_short_datetime, time_greeting

    app.jinja_env.filters["jdate"] = format_jdate
    app.jinja_env.filters["jdatetime"] = format_short_datetime
    app.jinja_env.globals["time_greeting"] = time_greeting

    @app.context_processor
    def inject_globals():
        from .services import load_settings

        try:
            settings = load_settings()
        except Exception:  # pragma: no cover - database not ready yet
            from .services import DEFAULT_SETTINGS

            settings = dict(DEFAULT_SETTINGS)
        return {
            "settings": settings,
            "library_name": settings.get("library_name", "کتابخانه دماوند"),
        }

    @app.template_filter("toman")
    def toman_filter(value) -> str:
        try:
            return f"{int(value):,}"
        except (TypeError, ValueError):
            return "0"

    # -- errors -------------------------------------------------------------
    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def too_large(_error):
        return render_template(
            "errors/403.html",
            message="حجم فایل ارسال‌شده بیش از حد مجاز است (حداکثر ۴ مگابایت).",
        ), 413

    @app.errorhandler(500)
    def server_error(_error):  # pragma: no cover
        db.session.rollback()
        return render_template("errors/500.html"), 500

    # -- security headers ---------------------------------------------------
    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        return response

    # -- uploaded covers ----------------------------------------------------
    @app.get("/static/uploads/<path:filename>")
    def uploaded_cover(filename: str):
        """Serve covers even when they are stored outside the static folder.

        On Vercel the writable directory is ``/tmp``, so uploaded files never
        reach ``public/static``. ``send_from_directory`` keeps the path safe.
        """
        return send_from_directory(app.config["UPLOAD_FOLDER"], filename, max_age=3600)

    # -- CLI ----------------------------------------------------------------
    from .cli import register_cli

    register_cli(app)

    # -- serverless bootstrap ----------------------------------------------
    # Vercel starts with an empty, ephemeral filesystem: create the schema and
    # load the demo data on the first request of each instance.
    if app.config.get("AUTO_INIT_DB"):
        with app.app_context():
            from .seed import ensure_database

            ensure_database()

    return app
