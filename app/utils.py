"""Small reusable helpers: dates, uploads, decorators."""
from __future__ import annotations

import os
import uuid
from datetime import date, datetime
from functools import wraps

from flask import abort, current_app, url_for
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename

from .models import User

# ---------------------------------------------------------------------------
# Jalali (Solar Hijri) date conversion
# ---------------------------------------------------------------------------
_JALALI_MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]


def gregorian_to_jalali(gy: int, gm: int, gd: int) -> tuple[int, int, int]:
    """Convert a Gregorian date to the Jalali calendar."""
    g_days_in_month = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    if gy > 1600:
        jy = 979
        gy -= 1600
    else:
        jy = 0
        gy -= 621
    gy2 = gy + 1 if gm > 2 else gy
    days = (
        365 * gy
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
        - 80
        + gd
        + g_days_in_month[gm - 1]
    )
    jy += 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + days // 31
        jd = 1 + days % 31
    else:
        jm = 7 + (days - 186) // 30
        jd = 1 + (days - 186) % 30
    return jy, jm, jd


def format_jdate(value, fmt: str = "numeric") -> str:
    """Jinja filter: format a date/datetime as a Jalali date."""
    if not value:
        return "—"
    if isinstance(value, datetime):
        value = value.date()
    if not isinstance(value, date):
        return str(value)
    jy, jm, jd = gregorian_to_jalali(value.year, value.month, value.day)
    if fmt == "long":
        return f"{jd} {_JALALI_MONTHS[jm - 1]} {jy}"
    return f"{jy}/{jm:02d}/{jd:02d}"


def format_short_datetime(value) -> str:
    if not value:
        return "—"
    return format_jdate(value)


def time_greeting() -> str:
    hour = datetime.now().hour
    if hour < 12:
        return "صبح بخیر"
    if hour < 17:
        return "وقت بخیر"
    return "شب بخیر"


# ---------------------------------------------------------------------------
# Access control
# ---------------------------------------------------------------------------
def role_required(*roles: str):
    """Restrict a view to authenticated, active users holding one of ``roles``."""

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                return current_app.login_manager.unauthorized()
            if not current_user.is_active:
                abort(403)
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def dashboard_endpoint_for(user) -> str:
    if user.is_admin:
        return "admin.dashboard"
    if user.is_librarian:
        return "librarian.dashboard"
    return "member.home"


# ---------------------------------------------------------------------------
# Membership numbers
# ---------------------------------------------------------------------------
def generate_membership_number() -> str:
    today = date.today()
    jy, _, _ = gregorian_to_jalali(today.year, today.month, today.day)
    prefix = f"MEM-{jy}-"
    last = (
        User.query.filter(User.membership_number.like(f"{prefix}%"))
        .order_by(User.membership_number.desc())
        .first()
    )
    sequence = 1
    if last and last.membership_number:
        try:
            sequence = int(last.membership_number.rsplit("-", 1)[-1]) + 1
        except ValueError:
            sequence = User.query.count() + 1
    candidate = f"{prefix}{sequence:04d}"
    # Extremely defensive: make sure the number is really free.
    while User.query.filter_by(membership_number=candidate).first() is not None:
        sequence += 1
        candidate = f"{prefix}{sequence:04d}"
    return candidate


# ---------------------------------------------------------------------------
# File uploads
# ---------------------------------------------------------------------------
_MAGIC_SIGNATURES = {
    b"\x89PNG\r\n\x1a\n": "png",
    b"\xff\xd8\xff": "jpg",
    b"GIF87a": "gif",
    b"GIF89a": "gif",
}


def allowed_upload(filename: str) -> bool:
    if "." not in filename:
        return False
    ext = filename.rsplit(".", 1)[1].lower()
    allowed = current_app.config.get("ALLOWED_UPLOAD_EXTENSIONS", set())
    return ext in allowed


def _sniff_image(header: bytes) -> str | None:
    for signature, ext in _MAGIC_SIGNATURES.items():
        if header.startswith(signature):
            return ext
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "webp"
    return None


def save_cover_image(file_storage) -> str | None:
    """Validate and persist an uploaded cover image.

    Returns the stored filename (relative to ``static/uploads``) or ``None``
    when no file was supplied. Raises ``ValueError`` for invalid files.
    """
    if file_storage is None or not getattr(file_storage, "filename", ""):
        return None
    original = secure_filename(file_storage.filename or "")
    if not allowed_upload(original):
        raise ValueError("فرمت فایل تصویر مجاز نیست. فرمت‌های مجاز: PNG، JPG، GIF، WEBP")

    head = file_storage.stream.read(16)
    file_storage.stream.seek(0)
    detected = _sniff_image(head)
    if detected is None:
        raise ValueError("فایل ارسال‌شده یک تصویر معتبر نیست.")
    if detected not in current_app.config.get("ALLOWED_UPLOAD_EXTENSIONS", set()):
        raise ValueError("فرمت فایل تصویر مجاز نیست.")

    upload_dir = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(upload_dir, exist_ok=True)
    filename = f"cover-{uuid.uuid4().hex}.{detected}"
    file_storage.save(os.path.join(upload_dir, filename))
    # Stored relative to the static folder so templates can use url_for directly.
    return f"uploads/{filename}"


def delete_cover_image(path_value: str | None) -> None:
    """Remove an uploaded cover. Seeded covers under images/ are kept."""
    if not path_value or not path_value.startswith("uploads/"):
        return
    path = os.path.join(
        current_app.config["UPLOAD_FOLDER"], os.path.basename(path_value)
    )
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:  # pragma: no cover - best effort cleanup
        pass


class SafeRedirect:
    """Validate that a redirect target is a local, relative URL."""

    @staticmethod
    def is_safe(target: str | None) -> bool:
        if not target:
            return False
        return target.startswith("/") and not target.startswith("//") and "\\" not in target


def safe_next_url(target: str | None, fallback_endpoint: str = "member.home") -> str:
    if SafeRedirect.is_safe(target):
        return target  # type: ignore[return-value]
    return url_for(fallback_endpoint)
