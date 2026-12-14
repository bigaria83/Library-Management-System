"""Shared pytest fixtures for the Library Management System test-suite."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app import create_app
from app.extensions import db
from app.models import (
    Book,
    Category,
    Fine,
    Loan,
    Reservation,
    User,
)
from app.services import ensure_default_settings, register_loan, set_setting


@pytest.fixture()
def app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        ensure_default_settings()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


# ---------------------------------------------------------------------------
# Factories
# ---------------------------------------------------------------------------
def make_user(
    *,
    username: str,
    role: str = "member",
    password: str = "secret123",
    is_active: bool = True,
    membership_number: str | None = None,
    first_name: str = "Test",
    last_name: str = "User",
) -> User:
    user = User(
        first_name=first_name,
        last_name=last_name,
        username=username,
        email=f"{username}@example.com",
        phone="09120000000",
        role=role,
        is_active=is_active,
        membership_number=membership_number or f"MEM-{username.upper()}",
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


@pytest.fixture()
def admin(app):
    return make_user(username="admin", role="admin", first_name="Admin", last_name="Boss")


@pytest.fixture()
def librarian(app):
    return make_user(username="librarian", role="librarian", first_name="Lib", last_name="Rarian")


@pytest.fixture()
def member(app):
    return make_user(username="member", first_name="Sara", last_name="Ahmadi")


@pytest.fixture()
def inactive_member(app):
    return make_user(username="inactive", is_active=False, first_name="Old", last_name="Member")


@pytest.fixture()
def category(app):
    category = Category(name="مهندسی نرم‌افزار", description="کتاب‌های تخصصی")
    db.session.add(category)
    db.session.commit()
    return category


@pytest.fixture()
def book(app, category):
    book = Book(
        title="مهندسی نرم‌افزار",
        author="سامرویل",
        isbn="978-600-0000-00-1",
        publisher="نشر دانشگاهی",
        publication_year=1400,
        category_id=category.id,
        total_copies=2,
        available_copies=2,
    )
    db.session.add(book)
    db.session.commit()
    return book


@pytest.fixture()
def unavailable_book(app, category):
    book = Book(
        title="طراحی نرم‌افزار",
        author="پرسمن",
        isbn="978-600-0000-00-2",
        category_id=category.id,
        total_copies=1,
        available_copies=0,
    )
    db.session.add(book)
    db.session.commit()
    return book


@pytest.fixture()
def other_book(app):
    book = Book(
        title="Clean Code",
        author="Robert C. Martin",
        isbn="978-600-0000-00-3",
        total_copies=3,
        available_copies=3,
    )
    db.session.add(book)
    db.session.commit()
    return book


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def login(client, username: str, password: str = "secret123"):
    return client.post(
        "/auth/login",
        data={"identifier": username, "password": password},
        follow_redirects=False,
    )


def logout(client):
    return client.get("/auth/logout", follow_redirects=False)


def make_loan(user: User, book: Book, *, days_ago: int = 0, due_in_days: int = 14) -> Loan:
    loan_date = date.today() - timedelta(days=days_ago)
    due_date = date.today() + timedelta(days=due_in_days)
    return register_loan(user, book, due_date=due_date, loan_date=loan_date)


def make_overdue_loan(user: User, book: Book, *, overdue_days: int = 3) -> Loan:
    return register_loan(
        user,
        book,
        loan_date=date.today() - timedelta(days=20),
        due_date=date.today() - timedelta(days=overdue_days),
    )


def make_unpaid_fine(user: User, book: Book, amount: int = 15000) -> Fine:
    loan = register_loan(
        user,
        book,
        loan_date=date.today() - timedelta(days=20),
        due_date=date.today() - timedelta(days=3),
    )
    fine = Fine(user_id=user.id, loan_id=loan.id, amount=amount)
    db.session.add(fine)
    db.session.commit()
    return fine


def make_reservation(user: User, book: Book) -> Reservation:
    reservation = Reservation(
        user_id=user.id,
        book_id=book.id,
        reservation_date=date.today(),
        status="pending",
    )
    db.session.add(reservation)
    db.session.commit()
    return reservation


__all__ = [
    "make_user",
    "login",
    "logout",
    "make_loan",
    "make_overdue_loan",
    "make_unpaid_fine",
    "make_reservation",
    "set_setting",
]
