"""Business logic for circulation (loans, returns, reservations, fines).

Keeping it here keeps the route handlers thin and makes the rules easy to test.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import func

from .extensions import db
from .models import (
    FINE_UNPAID,
    LOAN_ACTIVE,
    LOAN_RETURNED,
    RESERVATION_CANCELLED,
    RESERVATION_FULFILLED,
    RESERVATION_PENDING,
    ROLE_MEMBER,
    Book,
    Category,
    Fine,
    Loan,
    Reservation,
    Setting,
    User,
)

DEFAULT_SETTINGS = {
    "borrow_days": "14",
    "max_active_loans": "5",
    "daily_fine": "5000",
    "library_name": "کتابخانه دماوند",
    "library_subtitle": "سامانه مدیریت کتابخانه",
    "library_email": "library@damavand.ac.ir",
    "library_phone": "021-91000000",
    "library_address": "دانشگاه آزاد اسلامی واحد دماوند",
}

INT_KEYS = {"borrow_days", "max_active_loans", "daily_fine"}


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
def get_setting(key: str, default: str | None = None) -> str:
    row = Setting.query.filter_by(key=key).first()
    if row is not None:
        return row.value
    if default is not None:
        return default
    return DEFAULT_SETTINGS.get(key, "")


def get_int_setting(key: str, default: int | None = None) -> int:
    raw = get_setting(key, str(default) if default is not None else None)
    try:
        return int(raw)
    except (TypeError, ValueError):
        return int(DEFAULT_SETTINGS.get(key, default or 0))


def set_setting(key: str, value) -> None:
    row = Setting.query.filter_by(key=key).first()
    if row is None:
        row = Setting(key=key, value=str(value))
        db.session.add(row)
    else:
        row.value = str(value)
        row.updated_at = datetime.utcnow()


def load_settings() -> dict:
    """Return all settings merged with defaults, integers converted."""
    values = dict(DEFAULT_SETTINGS)
    for row in Setting.query.all():
        values[row.key] = row.value
    for key in INT_KEYS:
        try:
            values[key] = int(values[key])
        except (TypeError, ValueError):
            values[key] = int(DEFAULT_SETTINGS[key])
    return values


def ensure_default_settings() -> None:
    changed = False
    for key, value in DEFAULT_SETTINGS.items():
        if Setting.query.filter_by(key=key).first() is None:
            db.session.add(Setting(key=key, value=value))
            changed = True
    if changed:
        db.session.commit()


# ---------------------------------------------------------------------------
# Lending rules
# ---------------------------------------------------------------------------
def calculate_fine(days_overdue: int, daily_amount: int | None = None) -> int:
    """Fine = overdue days × daily fine amount."""
    if days_overdue <= 0:
        return 0
    if daily_amount is None:
        daily_amount = get_int_setting("daily_fine", 5000)
    return int(days_overdue) * int(daily_amount)


def validate_loan(user: User, book: Book, today: date | None = None) -> str | None:
    """Return an error message when ``user`` cannot borrow ``book``."""
    today = today or date.today()
    if not user.is_active:
        return "حساب کاربری این عضو غیرفعال است و امکان ثبت امانت وجود ندارد."
    if book.available_copies <= 0:
        return "هیچ نسخه‌ای از این کتاب برای امانت موجود نیست."
    max_loans = get_int_setting("max_active_loans", 5)
    if user.active_loans_count >= max_loans:
        return f"این عضو به سقف مجاز امانت فعال ({max_loans} کتاب) رسیده است."
    if user.unpaid_fine_total > 0:
        return "این عضو جریمه پرداخت‌نشده دارد؛ ابتدا باید جریمه تسویه شود."
    already = Loan.query.filter_by(user_id=user.id, book_id=book.id, status=LOAN_ACTIVE).first()
    if already is not None:
        return "این عضو در حال حاضر نسخه‌ای از همین کتاب را در امانت دارد."
    # Guard against corrupted inventory data.
    if book.available_copies > book.total_copies:
        return "موجودی کتاب نامعتبر است؛ لطفاً موجودی را اصلاح کنید."
    return None


def register_loan(
    user: User,
    book: Book,
    due_date: date | None = None,
    loan_date: date | None = None,
) -> Loan:
    """Create an active loan and decrement available copies atomically."""
    error = validate_loan(user, book, loan_date)
    if error:
        raise ValueError(error)

    loan_date = loan_date or date.today()
    if due_date is None:
        due_date = loan_date + timedelta(days=get_int_setting("borrow_days", 14))
    if due_date <= loan_date:
        raise ValueError("تاریخ سررسید باید بعد از تاریخ امانت باشد.")

    try:
        loan = Loan(
            user_id=user.id,
            book_id=book.id,
            loan_date=loan_date,
            due_date=due_date,
            status=LOAN_ACTIVE,
        )
        book.available_copies = book.available_copies - 1
        # A pending reservation of this member for this book is fulfilled now.
        reservation = Reservation.query.filter_by(
            user_id=user.id, book_id=book.id, status=RESERVATION_PENDING
        ).first()
        if reservation is not None:
            reservation.status = RESERVATION_FULFILLED
        db.session.add(loan)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return loan


def register_return(loan: Loan, return_date: date | None = None) -> tuple[Loan, Fine | None]:
    """Close an active loan, restore inventory and register an overdue fine."""
    if loan.status != LOAN_ACTIVE:
        raise ValueError("این امانت قبلاً بازگشت داده شده است.")
    return_date = return_date or date.today()
    if return_date < loan.loan_date:
        raise ValueError("تاریخ بازگشت نمی‌تواند قبل از تاریخ امانت باشد.")

    try:
        loan.return_date = return_date
        loan.status = LOAN_RETURNED

        book = loan.book
        if book.available_copies < book.total_copies:
            book.available_copies = book.available_copies + 1

        fine = None
        overdue_days = (return_date - loan.due_date).days
        if overdue_days > 0:
            amount = calculate_fine(overdue_days)
            if amount > 0:
                fine = loan.fine
                if fine is None:
                    fine = Fine(user_id=loan.user_id, loan_id=loan.id, amount=amount)
                    db.session.add(fine)
                else:
                    fine.amount = amount
                    fine.status = FINE_UNPAID
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return loan, fine


def pay_fine(fine: Fine, paid_at: datetime | None = None) -> Fine:
    if fine.status == "paid":
        raise ValueError("این جریمه قبلاً پرداخت شده است.")
    try:
        fine.status = "paid"
        fine.paid_at = paid_at or datetime.utcnow()
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return fine


# ---------------------------------------------------------------------------
# Reservations
# ---------------------------------------------------------------------------
def validate_reservation(user: User, book: Book) -> str | None:
    if not user.is_active:
        return "حساب کاربری شما غیرفعال است."
    if book.is_available:
        return "این کتاب در حال حاضر موجود است و نیازی به رزرو ندارد."
    existing = Reservation.query.filter_by(
        user_id=user.id, book_id=book.id, status=RESERVATION_PENDING
    ).first()
    if existing is not None:
        return "شما قبلاً این کتاب را رزرو کرده‌اید."
    return None


def create_reservation(user: User, book: Book) -> Reservation:
    error = validate_reservation(user, book)
    if error:
        raise ValueError(error)
    try:
        reservation = Reservation(
            user_id=user.id,
            book_id=book.id,
            reservation_date=date.today(),
            status=RESERVATION_PENDING,
        )
        db.session.add(reservation)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return reservation


def cancel_reservation(reservation: Reservation, user: User) -> Reservation:
    if reservation.user_id != user.id:
        raise PermissionError("شما اجازه لغو این رزرو را ندارید.")
    if reservation.status != RESERVATION_PENDING:
        raise ValueError("فقط رزروهای در انتظار قابل لغو هستند.")
    try:
        reservation.status = RESERVATION_CANCELLED
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    return reservation


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------
def library_stats() -> dict:
    """Aggregate figures straight from the database for dashboards."""
    today = date.today()
    total_users = User.query.count()
    total_members = User.query.filter_by(role=ROLE_MEMBER).count()
    total_librarians = User.query.filter(User.role.in_(["librarian", "admin"])).count()
    total_books = Book.query.count()
    total_copies = db.session.query(func.coalesce(func.sum(Book.total_copies), 0)).scalar() or 0
    available_copies = (
        db.session.query(func.coalesce(func.sum(Book.available_copies), 0)).scalar() or 0
    )
    active_loans = Loan.query.filter_by(status=LOAN_ACTIVE).count()
    overdue_loans = Loan.query.filter(
        Loan.status == LOAN_ACTIVE, Loan.due_date < today
    ).count()
    pending_reservations = Reservation.query.filter_by(status=RESERVATION_PENDING).count()
    unpaid_fines_total = (
        db.session.query(func.coalesce(func.sum(Fine.amount), 0))
        .filter(Fine.status == FINE_UNPAID)
        .scalar()
        or 0
    )
    unpaid_fines_count = Fine.query.filter_by(status=FINE_UNPAID).count()
    paid_fines_total = (
        db.session.query(func.coalesce(func.sum(Fine.amount), 0))
        .filter(Fine.status == "paid")
        .scalar()
        or 0
    )
    total_loans = Loan.query.count()
    returned_loans = Loan.query.filter_by(status=LOAN_RETURNED).count()
    return {
        "total_users": total_users,
        "total_members": total_members,
        "total_librarians": total_librarians,
        "total_books": total_books,
        "total_copies": int(total_copies),
        "available_copies": int(available_copies),
        "borrowed_copies": int(total_copies) - int(available_copies),
        "active_loans": active_loans,
        "overdue_loans": overdue_loans,
        "pending_reservations": pending_reservations,
        "unpaid_fines_total": int(unpaid_fines_total),
        "unpaid_fines_count": unpaid_fines_count,
        "paid_fines_total": int(paid_fines_total),
        "total_loans": total_loans,
        "returned_loans": returned_loans,
    }


def monthly_loans(months: int = 8) -> list[dict]:
    """Loan counts per month for the most recent ``months`` months."""
    today = date.today()
    buckets: list[dict] = []
    # Build month buckets oldest -> newest
    year, month = today.year, today.month
    for _ in range(months):
        buckets.append({"year": year, "month": month, "count": 0})
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    buckets.reverse()

    start = date(buckets[0]["year"], buckets[0]["month"], 1)
    rows = (
        db.session.query(Loan.loan_date, func.count(Loan.id))
        .filter(Loan.loan_date >= start)
        .group_by(Loan.loan_date)
        .all()
    )
    counts: dict[tuple[int, int], int] = {}
    for loan_date, count in rows:
        key = (loan_date.year, loan_date.month)
        counts[key] = counts.get(key, 0) + count
    for bucket in buckets:
        bucket["count"] = counts.get((bucket["year"], bucket["month"]), 0)
    max_count = max([b["count"] for b in buckets] + [1])
    from .utils import gregorian_to_jalali

    for bucket in buckets:
        jy, jm, _ = gregorian_to_jalali(bucket["year"], bucket["month"], 1)
        from .utils import _JALALI_MONTHS

        bucket["label"] = _JALALI_MONTHS[jm - 1]
        bucket["height"] = int(round(bucket["count"] / max_count * 100)) if max_count else 0
    return buckets


def category_stats() -> list[dict]:
    rows = (
        db.session.query(
            Category.name,
            func.count(Book.id),
            func.coalesce(func.sum(Book.total_copies), 0),
        )
        .outerjoin(Book, Book.category_id == Category.id)
        .group_by(Category.id)
        .order_by(func.count(Book.id).desc())
        .all()
    )
    total = sum(r[1] for r in rows) or 1
    result = []
    for name, books, copies in rows:
        result.append(
            {
                "name": name,
                "books": int(books),
                "copies": int(copies),
                "percent": int(round(books / total * 100)),
            }
        )
    return result
