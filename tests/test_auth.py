"""Authentication and registration tests."""
from __future__ import annotations

from app.extensions import db
from app.models import User

from .conftest import login, logout


def test_login_success_redirects_member_home(client, member):
    response = login(client, "member")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")


def test_login_success_redirects_staff_to_dashboard(client, librarian, admin):
    response = login(client, "librarian")
    assert response.status_code == 302
    assert "/librarian/" in response.headers["Location"]

    logout(client)
    response = login(client, "admin")
    assert response.status_code == 302
    assert "/admin/" in response.headers["Location"]


def test_login_with_email_and_membership_number(client, member):
    response = login(client, "member@example.com")
    assert response.status_code == 302

    logout(client)
    response = login(client, "MEM-MEMBER")
    assert response.status_code == 302


def test_login_with_wrong_password_fails(client, member):
    response = login(client, "member", "wrong-password")
    assert response.status_code == 200
    assert "اشتباه".encode() in response.data


def test_inactive_user_cannot_login(client, inactive_member):
    response = login(client, "inactive")
    assert response.status_code == 200
    assert "غیرفعال".encode() in response.data


def test_logout_clears_session(app, client, member):
    login(client, "member")
    with client.session_transaction() as session:
        assert "_user_id" in session

    response = logout(client)
    assert response.status_code == 302
    with client.session_transaction() as session:
        assert "_user_id" not in session


def test_login_page_is_public(client):
    assert client.get("/auth/login").status_code == 200
    assert client.get("/auth/register").status_code == 200


def test_registration_creates_member(client, app):
    response = client.post(
        "/auth/register",
        data={
            "first_name": "Negin",
            "last_name": "Karimi",
            "username": "negin",
            "email": "negin@example.com",
            "phone": "09121234567",
            "password": "StrongPass1",
            "confirm_password": "StrongPass1",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")

    user = User.query.filter_by(username="negin").first()
    assert user is not None
    assert user.role == "member"
    assert user.is_active is True
    assert user.membership_number.startswith("MEM-")
    assert user.check_password("StrongPass1")
    assert user.password_hash != "StrongPass1"


def test_registration_rejects_duplicate_username(client, member):
    response = client.post(
        "/auth/register",
        data={
            "first_name": "Dup",
            "last_name": "User",
            "username": "member",
            "email": "unique@example.com",
            "phone": "09121234567",
            "password": "StrongPass1",
            "confirm_password": "StrongPass1",
        },
    )
    assert response.status_code == 200
    assert "قبلاً ثبت شده".encode() in response.data
    assert User.query.filter_by(email="unique@example.com").count() == 0


def test_registration_rejects_duplicate_email(client, member):
    response = client.post(
        "/auth/register",
        data={
            "first_name": "Dup",
            "last_name": "User",
            "username": "uniqueuser",
            "email": "member@example.com",
            "phone": "09121234567",
            "password": "StrongPass1",
            "confirm_password": "StrongPass1",
        },
    )
    assert response.status_code == 200
    assert "قبلاً".encode() in response.data
    assert User.query.filter_by(username="uniqueuser").count() == 0


def test_registration_rejects_password_mismatch(client, app):
    response = client.post(
        "/auth/register",
        data={
            "first_name": "Dup",
            "last_name": "User",
            "username": "mismatch",
            "email": "mismatch@example.com",
            "phone": "09121234567",
            "password": "StrongPass1",
            "confirm_password": "StrongPass2",
        },
    )
    assert response.status_code == 200
    assert "یکسان نیست".encode() in response.data
    assert User.query.filter_by(username="mismatch").count() == 0
