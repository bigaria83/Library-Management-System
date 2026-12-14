"""Role-based access control (backend, not just hidden UI)."""
from __future__ import annotations

import pytest

from .conftest import login

PROTECTED_PAGES = ["/librarian/", "/librarian/books", "/librarian/loans", "/admin/users"]


@pytest.mark.parametrize("path", PROTECTED_PAGES)
def test_anonymous_is_redirected_to_login(client, path):
    response = client.get(path)
    assert response.status_code == 302
    assert "/auth/login" in response.headers["Location"]


def test_member_cannot_access_librarian_area(client, member):
    login(client, "member")
    assert client.get("/librarian/").status_code == 403
    assert client.get("/librarian/books").status_code == 403
    assert client.get("/librarian/loans").status_code == 403


def test_member_cannot_access_admin_area(client, member):
    login(client, "member")
    assert client.get("/admin/").status_code == 403
    assert client.get("/admin/users").status_code == 403
    assert client.get("/admin/reports").status_code == 403


def test_librarian_cannot_access_admin_area(client, librarian):
    login(client, "librarian")
    assert client.get("/librarian/").status_code == 200
    assert client.get("/admin/users").status_code == 403
    assert client.get("/admin/settings").status_code == 403


def test_admin_can_access_librarian_and_admin_areas(client, admin):
    login(client, "admin")
    assert client.get("/librarian/").status_code == 200
    assert client.get("/admin/").status_code == 200
    assert client.get("/admin/users").status_code == 200
    assert client.get("/admin/reports").status_code == 200
    assert client.get("/admin/settings").status_code == 200


def test_member_home_redirects_staff_to_their_dashboard(client, librarian):
    login(client, "librarian")
    response = client.get("/")
    assert response.status_code == 302
    assert "/librarian/" in response.headers["Location"]


def test_staff_can_browse_catalogue_but_cannot_reserve(client, librarian, unavailable_book):
    login(client, "librarian")
    assert client.get("/books").status_code == 200
    # reserve endpoint is member-only
    assert client.post(f"/books/{unavailable_book.id}/reserve").status_code == 403
