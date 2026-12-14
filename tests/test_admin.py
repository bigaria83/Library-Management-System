"""Administrator user management, settings and reports tests."""
from __future__ import annotations

from app.extensions import db
from app.models import Setting, User

from .conftest import login


def _user_payload(**overrides):
    data = {
        "first_name": "New",
        "last_name": "Librarian",
        "username": "newlib",
        "email": "newlib@example.com",
        "phone": "09121112233",
        "role": "librarian",
        "password": "Password123",
        "is_active": "y",
    }
    data.update(overrides)
    return data


def test_admin_creates_user(client, admin, app):
    login(client, "admin")
    response = client.post("/admin/users/new", data=_user_payload(), follow_redirects=False)
    assert response.status_code == 302
    assert "/admin/users" in response.headers["Location"]

    user = User.query.filter_by(username="newlib").first()
    assert user is not None
    assert user.role == "librarian"
    assert user.is_active is True
    assert user.membership_number
    assert user.check_password("Password123")


def test_admin_creating_user_requires_password(client, admin):
    login(client, "admin")
    response = client.post(
        "/admin/users/new", data=_user_payload(password="", username="nopass")
    )
    assert response.status_code == 200
    assert "رمز عبور" in response.get_data(as_text=True)
    assert User.query.filter_by(username="nopass").count() == 0


def test_admin_rejects_duplicate_user(client, admin, member):
    login(client, "admin")
    response = client.post(
        "/admin/users/new", data=_user_payload(username=member.username, email="x@example.com")
    )
    assert response.status_code == 200
    assert User.query.filter_by(email="x@example.com").count() == 0


def test_admin_edits_user_and_can_reset_password(client, admin, librarian):
    login(client, "admin")
    response = client.post(
        f"/admin/users/{librarian.id}/edit",
        data=_user_payload(
            first_name="Updated",
            username=librarian.username,
            email=librarian.email,
            password="BrandNew123",
        ),
        follow_redirects=False,
    )
    assert response.status_code == 302
    refreshed = db.session.get(User, librarian.id)
    assert refreshed.first_name == "Updated"
    assert refreshed.check_password("BrandNew123")


def test_admin_cannot_deactivate_self(client, admin):
    login(client, "admin")
    response = client.post(f"/admin/users/{admin.id}/toggle", follow_redirects=True)
    assert response.status_code == 200
    assert "حساب خودتان".encode() in response.data
    assert db.session.get(User, admin.id).is_active is True


def test_admin_toggles_other_user(client, admin, member):
    login(client, "admin")
    response = client.post(f"/admin/users/{member.id}/toggle", follow_redirects=False)
    assert response.status_code == 302
    assert db.session.get(User, member.id).is_active is False

    client.post(f"/admin/users/{member.id}/toggle")
    assert db.session.get(User, member.id).is_active is True


def test_admin_user_search_and_filters(client, admin, member):
    login(client, "admin")
    html = client.get("/admin/users?q=member").get_data(as_text=True)
    assert "member" in html
    assert client.get("/admin/users?role=admin").status_code == 200
    assert client.get("/admin/users?status=inactive").status_code == 200


def test_admin_updates_settings(client, admin):
    login(client, "admin")
    response = client.post(
        "/admin/settings",
        data={
            "library_name": "کتابخانه آزمایشی",
            "library_subtitle": "سامانه تست",
            "library_email": "test@example.com",
            "library_phone": "02112345678",
            "library_address": "تهران",
            "borrow_days": "21",
            "max_active_loans": "3",
            "daily_fine": "8000",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302

    values = {row.key: row.value for row in Setting.query.all()}
    assert values["library_name"] == "کتابخانه آزمایشی"
    assert values["borrow_days"] == "21"
    assert values["max_active_loans"] == "3"
    assert values["daily_fine"] == "8000"


def test_settings_validation_rejects_bad_values(client, admin):
    login(client, "admin")
    response = client.post(
        "/admin/settings",
        data={
            "library_name": "",
            "library_email": "not-an-email",
            "borrow_days": "0",
            "max_active_loans": "0",
            "daily_fine": "-5",
        },
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "field-error" in html
    assert Setting.query.filter_by(key="borrow_days").first().value == "14"
    assert Setting.query.filter_by(key="daily_fine").first().value == "5000"


def test_reports_and_dashboard_render_real_statistics(
    client, admin, member, book, librarian
):
    from .conftest import make_loan

    make_loan(member, book)
    login(client, "admin")
    reports = client.get("/admin/reports")
    assert reports.status_code == 200
    html = reports.get_data(as_text=True)
    assert "مهندسی نرم‌افزار" in html
    assert "گزارش" in html

    dashboard = client.get("/admin/")
    assert dashboard.status_code == 200
    assert "مهندسی نرم‌افزار" in dashboard.get_data(as_text=True)
