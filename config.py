"""Application configuration.

Values can be overridden with environment variables (see .env.example).
"""
import os
import tempfile
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Vercel sets these variables automatically inside its build/runtime.
IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _runtime_dir() -> Path:
    """Directory that may be written to at runtime.

    On Vercel only ``/tmp`` is writable, so the SQLite file and uploaded covers
    live there. Locally everything stays inside the project.
    """
    configured = os.environ.get("RUNTIME_DIR")
    if configured:
        return Path(configured)
    if IS_VERCEL:
        return Path(tempfile.gettempdir())
    return BASE_DIR / "instance"


def _database_url() -> str:
    """Explicit DATABASE_URL wins; otherwise a writable SQLite file is used."""
    url = os.environ.get("DATABASE_URL")
    if url:
        # SQLAlchemy 2 needs the ``postgresql://`` prefix (Heroku/Vercel use
        # ``postgres://``), so normalise it here.
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        return url
    return "sqlite:///" + str(_runtime_dir() / "library.db")


RUNTIME_DIR = _runtime_dir()


class Config:
    """Base configuration shared by every environment."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-me-in-production")
    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Static assets live in ``public/static`` so Vercel can serve them from its
    # CDN while ``url_for('static', ...)`` keeps working unchanged.
    STATIC_FOLDER = str(BASE_DIR / "public" / "static")

    # Uploads
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or str(
        RUNTIME_DIR / "uploads" if IS_VERCEL else BASE_DIR / "public" / "static" / "uploads"
    )
    ALLOWED_UPLOAD_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
    MAX_CONTENT_LENGTH = 4 * 1024 * 1024  # 4 MB

    # Serverless platforms start from an empty filesystem on every cold start.
    AUTO_INIT_DB = _bool_env("AUTO_INIT_DB", IS_VERCEL)

    # Session hardening
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool_env("SESSION_COOKIE_SECURE", False)
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_DURATION = timedelta(days=7)
    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    WTF_CSRF_TIME_LIMIT = None

    # Library defaults (also editable by admin at runtime from Settings page)
    DEFAULT_BORROW_DAYS = int(os.environ.get("DEFAULT_BORROW_DAYS", 14))
    DEFAULT_MAX_ACTIVE_LOANS = int(os.environ.get("DEFAULT_MAX_ACTIVE_LOANS", 5))
    DEFAULT_DAILY_FINE = int(os.environ.get("DEFAULT_DAILY_FINE", 5000))

    # Localisation
    LANGUAGE = "fa"
    TIMEZONE_OFFSET_DAYS = 0


class DevelopmentConfig(Config):
    DEBUG = True
    ENV = "development"


class TestingConfig(Config):
    TESTING = True
    DEBUG = False
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SERVER_NAME = "localhost"
    # Static files do not need to exist during tests


class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = _bool_env("SESSION_COOKIE_SECURE", True)


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
