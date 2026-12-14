"""Database models for the Library Management System."""
from __future__ import annotations

from datetime import date, datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
ROLE_MEMBER = "member"
ROLE_LIBRARIAN = "librarian"
ROLE_ADMIN = "admin"

ROLE_LABELS = {
    ROLE_MEMBER: "عضو",
    ROLE_LIBRARIAN: "کتابدار",
    ROLE_ADMIN: "مدیر سیستم",
}

LOAN_ACTIVE = "active"
LOAN_RETURNED = "returned"
LOAN_LABELS = {LOAN_ACTIVE: "فعال", LOAN_RETURNED: "بازگشت داده شد"}

RESERVATION_PENDING = "pending"
RESERVATION_FULFILLED = "fulfilled"
RESERVATION_CANCELLED = "cancelled"
RESERVATION_LABELS = {
    RESERVATION_PENDING: "در انتظار",
    RESERVATION_FULFILLED: "تأمین شد",
    RESERVATION_CANCELLED: "لغو شد",
}

FINE_UNPAID = "unpaid"
FINE_PAID = "paid"
FINE_LABELS = {FINE_UNPAID: "پرداخت‌نشده", FINE_PAID: "پرداخت‌شده"}


def utcnow() -> datetime:
    return datetime.utcnow()


class TimestampMixin:
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(80), nullable=False)
    last_name = db.Column(db.String(80), nullable=False)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(30), nullable=True)
    membership_number = db.Column(db.String(30), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default=ROLE_MEMBER, index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    loans = db.relationship(
        "Loan", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    reservations = db.relationship(
        "Reservation", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    fines = db.relationship(
        "Fine", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )

    # -- password helpers ---------------------------------------------------
    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, password)

    # -- display helpers ----------------------------------------------------
    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def role_label(self) -> str:
        return ROLE_LABELS.get(self.role, self.role)

    @property
    def initials(self) -> str:
        return f"{self.first_name[:1]}{self.last_name[:1]}".strip() or self.username[:2].upper()

    @property
    def is_member(self) -> bool:
        return self.role == ROLE_MEMBER

    @property
    def is_librarian(self) -> bool:
        return self.role == ROLE_LIBRARIAN

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN

    @property
    def is_staff(self) -> bool:
        return self.role in (ROLE_LIBRARIAN, ROLE_ADMIN)

    # -- aggregated values --------------------------------------------------
    @property
    def active_loans(self):
        return self.loans.filter_by(status=LOAN_ACTIVE).order_by(Loan.due_date.asc()).all()

    @property
    def active_loans_count(self) -> int:
        return self.loans.filter_by(status=LOAN_ACTIVE).count()

    @property
    def unpaid_fine_total(self) -> int:
        total = (
            db.session.query(db.func.coalesce(db.func.sum(Fine.amount), 0))
            .filter(Fine.user_id == self.id, Fine.status == FINE_UNPAID)
            .scalar()
        )
        return int(total or 0)

    @property
    def pending_reservations(self):
        return (
            self.reservations.filter_by(status=RESERVATION_PENDING)
            .order_by(Reservation.reservation_date.desc())
            .all()
        )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User {self.username} ({self.role})>"


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------
class Category(db.Model):
    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)

    books = db.relationship("Book", back_populates="category", lazy="dynamic")

    @property
    def book_count(self) -> int:
        return self.books.count()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Category {self.name}>"


class Book(TimestampMixin, db.Model):
    __tablename__ = "books"
    __table_args__ = (
        db.CheckConstraint("total_copies >= 0", name="ck_books_total_positive"),
        db.CheckConstraint("available_copies >= 0", name="ck_books_available_positive"),
        db.CheckConstraint(
            "available_copies <= total_copies", name="ck_books_available_le_total"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False, index=True)
    author = db.Column(db.String(160), nullable=False, index=True)
    isbn = db.Column(db.String(32), unique=True, nullable=False, index=True)
    publisher = db.Column(db.String(160), nullable=True)
    publication_year = db.Column(db.Integer, nullable=True)
    category_id = db.Column(
        db.Integer, db.ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    description = db.Column(db.Text, nullable=True)
    cover_image = db.Column(db.String(255), nullable=True)
    total_copies = db.Column(db.Integer, nullable=False, default=1)
    available_copies = db.Column(db.Integer, nullable=False, default=1)

    category = db.relationship("Category", back_populates="books")
    # Children are removed explicitly in the delete view inside one transaction.
    loans = db.relationship("Loan", back_populates="book", lazy="dynamic")
    reservations = db.relationship("Reservation", back_populates="book", lazy="dynamic")

    @property
    def is_available(self) -> bool:
        return self.available_copies > 0

    @property
    def availability_label(self) -> str:
        return "موجود" if self.is_available else "ناموجود"

    @property
    def active_loan_count(self) -> int:
        return self.loans.filter_by(status=LOAN_ACTIVE).count()

    @property
    def pending_reservation_count(self) -> int:
        return self.reservations.filter_by(status=RESERVATION_PENDING).count()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Book {self.title}>"


# ---------------------------------------------------------------------------
# Circulation
# ---------------------------------------------------------------------------
class Loan(db.Model):
    __tablename__ = "loans"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey("books.id", ondelete="CASCADE"), nullable=False)
    loan_date = db.Column(db.Date, nullable=False, default=date.today)
    due_date = db.Column(db.Date, nullable=False)
    return_date = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(20), nullable=False, default=LOAN_ACTIVE, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="loans")
    book = db.relationship("Book", back_populates="loans")
    fine = db.relationship(
        "Fine", back_populates="loan", uselist=False, cascade="all, delete-orphan"
    )

    @property
    def is_overdue(self) -> bool:
        if self.status != LOAN_ACTIVE:
            return False
        return self.due_date < date.today()

    @property
    def days_overdue(self) -> int:
        reference = self.return_date or date.today()
        if self.status == LOAN_RETURNED and self.return_date:
            delta = (self.return_date - self.due_date).days
        else:
            delta = (reference - self.due_date).days
        return max(delta, 0)

    @property
    def status_label(self) -> str:
        if self.status == LOAN_ACTIVE and self.is_overdue:
            return "دیرکرد"
        return LOAN_LABELS.get(self.status, self.status)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Loan {self.id} user={self.user_id} book={self.book_id}>"


class Reservation(db.Model):
    __tablename__ = "reservations"
    __table_args__ = (
        db.UniqueConstraint(
            "user_id", "book_id", "status", name="uq_reservation_user_book_status"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey("books.id", ondelete="CASCADE"), nullable=False)
    reservation_date = db.Column(db.Date, nullable=False, default=date.today)
    status = db.Column(
        db.String(20), nullable=False, default=RESERVATION_PENDING, index=True
    )
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", back_populates="reservations")
    book = db.relationship("Book", back_populates="reservations")

    @property
    def status_label(self) -> str:
        return RESERVATION_LABELS.get(self.status, self.status)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Reservation {self.id} user={self.user_id} book={self.book_id}>"


class Fine(db.Model):
    __tablename__ = "fines"
    __table_args__ = (db.UniqueConstraint("loan_id", name="uq_fines_loan"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    loan_id = db.Column(db.Integer, db.ForeignKey("loans.id", ondelete="CASCADE"), nullable=False)
    amount = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default=FINE_UNPAID, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    paid_at = db.Column(db.DateTime, nullable=True)

    user = db.relationship("User", back_populates="fines")
    loan = db.relationship("Loan", back_populates="fine")

    @property
    def status_label(self) -> str:
        return FINE_LABELS.get(self.status, self.status)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Fine {self.id} amount={self.amount} status={self.status}>"


class Setting(db.Model):
    """Simple key/value store for runtime configuration editable by admins."""

    __tablename__ = "settings"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(80), unique=True, nullable=False)
    value = db.Column(db.String(255), nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Setting {self.key}={self.value}>"
