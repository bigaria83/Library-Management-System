"""Reservation and fine payment tests."""
from __future__ import annotations

from datetime import datetime

from app.extensions import db
from app.models import Fine, Reservation

from .conftest import login, make_overdue_loan, make_reservation, make_unpaid_fine


# ---------------------------------------------------------------------------
# Reservations
# ---------------------------------------------------------------------------
def test_member_reserves_unavailable_book(client, member, unavailable_book):
    login(client, "member")
    response = client.post(
        f"/books/{unavailable_book.id}/reserve", follow_redirects=False
    )
    assert response.status_code == 302

    reservation = Reservation.query.filter_by(
        user_id=member.id, book_id=unavailable_book.id
    ).first()
    assert reservation is not None
    assert reservation.status == "pending"


def test_cannot_reserve_available_book(client, member, book):
    login(client, "member")
    response = client.post(f"/books/{book.id}/reserve", follow_redirects=True)
    assert response.status_code == 200
    assert "نیازی به رزرو".encode() in response.data
    assert Reservation.query.count() == 0


def test_cannot_reserve_same_book_twice(client, member, unavailable_book):
    make_reservation(member, unavailable_book)
    login(client, "member")
    response = client.post(
        f"/books/{unavailable_book.id}/reserve", follow_redirects=True
    )
    assert response.status_code == 200
    assert "قبلاً این کتاب را رزرو".encode() in response.data
    assert Reservation.query.count() == 1


def test_member_cancels_own_reservation(client, member, unavailable_book):
    reservation = make_reservation(member, unavailable_book)
    login(client, "member")
    response = client.post(
        f"/member/reservations/{reservation.id}/cancel", follow_redirects=False
    )
    assert response.status_code == 302
    assert db.session.get(Reservation, reservation.id).status == "cancelled"


def test_member_cannot_cancel_another_users_reservation(
    client, member, unavailable_book, app
):
    from .conftest import make_user

    other = make_user(username="other", first_name="Other", last_name="Member")
    reservation = make_reservation(other, unavailable_book)
    login(client, "member")
    response = client.post(f"/member/reservations/{reservation.id}/cancel")
    assert response.status_code == 403
    assert db.session.get(Reservation, reservation.id).status == "pending"


def test_librarian_fulfills_reservation(client, librarian, member, unavailable_book):
    reservation = make_reservation(member, unavailable_book)
    login(client, "librarian")
    response = client.post(
        f"/librarian/reservations/{reservation.id}/fulfill", follow_redirects=False
    )
    assert response.status_code == 302
    assert db.session.get(Reservation, reservation.id).status == "fulfilled"


def test_librarian_cancels_reservation(client, librarian, member, unavailable_book):
    reservation = make_reservation(member, unavailable_book)
    login(client, "librarian")
    client.post(f"/librarian/reservations/{reservation.id}/cancel")
    assert db.session.get(Reservation, reservation.id).status == "cancelled"


def test_registering_loan_fulfills_pending_reservation(
    client, librarian, member, book
):
    from app.services import register_return
    from .conftest import make_loan, make_user

    # Take both copies so the book is unavailable, then reserve it as `member`.
    own_loan = make_loan(member, book)
    other = make_user(username="other", first_name="Other", last_name="Member")
    make_loan(other, book)
    assert db.session.get(type(book), book.id).available_copies == 0
    reservation = make_reservation(member, book)

    # Returning member's own copy makes a copy available again.
    register_return(own_loan)

    login(client, "librarian")
    response = client.post(
        "/librarian/loans",
        data={
            "member": member.membership_number,
            "book": book.isbn,
            "due_date": "",
            "submit": "1",
        },
    )
    assert response.status_code == 302
    assert db.session.get(Reservation, reservation.id).status == "fulfilled"


# ---------------------------------------------------------------------------
# Fines
# ---------------------------------------------------------------------------
def test_librarian_pays_unpaid_fine(client, librarian, member, book):
    fine = make_unpaid_fine(member, book, amount=12000)
    fine_id = fine.id
    login(client, "librarian")
    response = client.post(f"/librarian/fines/{fine_id}/pay", follow_redirects=False)
    assert response.status_code == 302

    refreshed = db.session.get(Fine, fine_id)
    assert refreshed.status == "paid"
    assert refreshed.paid_at is not None
    assert isinstance(refreshed.paid_at, datetime)


def test_paying_twice_is_rejected(client, librarian, member, book):
    fine = make_unpaid_fine(member, book)
    fine_id = fine.id
    login(client, "librarian")
    client.post(f"/librarian/fines/{fine_id}/pay")
    response = client.post(f"/librarian/fines/{fine_id}/pay", follow_redirects=True)
    assert response.status_code == 200
    assert "قبلاً پرداخت".encode() in response.data


def test_member_dashboard_lists_fines(client, member, book):
    fine = make_unpaid_fine(member, book, amount=7000)
    login(client, "member")
    html = client.get("/member/dashboard").get_data(as_text=True)
    assert "7,000" in html
    assert "پرداخت‌نشده" in html


def test_member_cannot_pay_fine(client, member, book):
    fine = make_unpaid_fine(member, book)
    login(client, "member")
    assert client.post(f"/librarian/fines/{fine.id}/pay").status_code == 403


def test_fines_page_totals(client, librarian, member, book, other_book):
    make_unpaid_fine(member, book, amount=4000)
    login(client, "librarian")
    response = client.get("/librarian/fines?status=all")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "4,000" in html
