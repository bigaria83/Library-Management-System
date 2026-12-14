"""Loan registration and return tests (routes + business rules)."""
from __future__ import annotations

from datetime import date, timedelta

from app.extensions import db
from app.models import Book, Fine, Loan

from .conftest import login, make_loan, make_overdue_loan, make_unpaid_fine


def _loan_data(user, item, **overrides):
    data = {
        "member": user.membership_number,
        "book": item.isbn,
        "due_date": "",
        "submit": "ثبت امانت",
    }
    data.update(overrides)
    return data


def test_librarian_registers_loan(client, librarian, member, book):
    login(client, "librarian")
    response = client.post(
        "/librarian/loans", data=_loan_data(member, book), follow_redirects=False
    )
    assert response.status_code == 302

    loan = Loan.query.filter_by(user_id=member.id, book_id=book.id).first()
    assert loan is not None
    assert loan.status == "active"
    assert loan.due_date == date.today() + timedelta(days=14)
    assert db.session.get(Book, book.id).available_copies == 1


def test_loan_is_registered_without_submit_button_value(client, librarian, member, book):
    """Regression: browsers/JS may omit the submit button from POST data."""
    login(client, "librarian")
    response = client.post(
        "/librarian/loans",
        data={"member": member.membership_number, "book": book.isbn, "due_date": ""},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert Loan.query.filter_by(user_id=member.id, book_id=book.id).count() == 1
    assert db.session.get(Book, book.id).available_copies == 1


def test_loan_accepts_username_and_book_title(client, librarian, member, book):
    login(client, "librarian")
    response = client.post(
        "/librarian/loans",
        data=_loan_data(member, book, member="member", book="مهندسی"),
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert Loan.query.filter_by(user_id=member.id, book_id=book.id).count() == 1


def test_loan_rejects_inactive_member(client, librarian, inactive_member, book):
    login(client, "librarian")
    response = client.post(
        "/librarian/loans",
        data=_loan_data(inactive_member, book),
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "غیرفعال".encode() in response.data
    assert Loan.query.count() == 0


def test_loan_rejects_unavailable_book(client, librarian, member, unavailable_book):
    login(client, "librarian")
    response = client.post(
        "/librarian/loans",
        data=_loan_data(member, unavailable_book),
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "موجود نیست".encode() in response.data
    assert Loan.query.count() == 0


def test_loan_respects_max_active_loans(client, librarian, member, book, other_book):
    from app.services import set_setting

    set_setting("max_active_loans", "1")
    db.session.commit()
    make_loan(member, book)

    login(client, "librarian")
    response = client.post(
        "/librarian/loans",
        data=_loan_data(member, other_book),
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "سقف مجاز".encode() in response.data
    assert Loan.query.filter_by(book_id=other_book.id).count() == 0


def test_loan_rejected_when_member_has_unpaid_fine(
    client, librarian, member, book, other_book
):
    make_unpaid_fine(member, book)
    login(client, "librarian")
    response = client.post(
        "/librarian/loans",
        data=_loan_data(member, other_book),
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "جریمه پرداخت‌نشده".encode() in response.data
    assert Loan.query.filter_by(book_id=other_book.id).count() == 0


def test_cannot_borrow_same_book_twice(client, librarian, member, book):
    make_loan(member, book)
    login(client, "librarian")
    response = client.post(
        "/librarian/loans", data=_loan_data(member, book), follow_redirects=True
    )
    assert response.status_code == 200
    assert "همین کتاب".encode() in response.data
    assert Loan.query.filter_by(user_id=member.id, book_id=book.id).count() == 1


def test_loan_rejects_past_due_date(client, librarian, member, book):
    login(client, "librarian")
    response = client.post(
        "/librarian/loans",
        data=_loan_data(
            member,
            book,
            due_date=(date.today() - timedelta(days=1)).isoformat(),
        ),
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "بعد از تاریخ امانت".encode() in response.data
    assert Loan.query.count() == 0


def test_return_updates_status_inventory_and_creates_fine(
    client, librarian, member, book
):
    loan = make_overdue_loan(member, book, overdue_days=3)
    loan_id = loan.id
    assert db.session.get(Book, book.id).available_copies == 1

    login(client, "librarian")
    response = client.post(f"/librarian/loans/{loan_id}/return", follow_redirects=True)
    assert response.status_code == 200

    refreshed = db.session.get(Loan, loan_id)
    assert refreshed.status == "returned"
    assert refreshed.return_date == date.today()
    assert db.session.get(Book, book.id).available_copies == 2

    fine = Fine.query.filter_by(loan_id=loan_id).first()
    assert fine is not None
    assert fine.amount == 3 * 5000
    assert fine.status == "unpaid"


def test_return_without_overdue_creates_no_fine(client, librarian, member, book):
    loan = make_loan(member, book)
    loan_id = loan.id
    login(client, "librarian")
    client.post(f"/librarian/loans/{loan_id}/return")
    assert Fine.query.filter_by(loan_id=loan_id).count() == 0


def test_returning_twice_is_rejected(client, librarian, member, book):
    loan = make_overdue_loan(member, book)
    loan_id = loan.id
    login(client, "librarian")
    client.post(f"/librarian/loans/{loan_id}/return")
    response = client.post(f"/librarian/loans/{loan_id}/return", follow_redirects=True)
    assert response.status_code == 200
    assert "قبلاً بازگشت".encode() in response.data
    assert db.session.get(Book, book.id).available_copies == 2


def test_return_by_id_form(client, librarian, member, book):
    loan = make_loan(member, book)
    loan_id = loan.id
    login(client, "librarian")
    response = client.post(
        "/librarian/loans/return",
        data={"loan_id": loan_id, "return_date": date.today().isoformat()},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert db.session.get(Loan, loan_id).status == "returned"


def test_return_by_id_with_explicit_overdue_date(client, librarian, member, book):
    loan = make_loan(member, book)
    loan_id = loan.id
    return_date = loan.due_date + timedelta(days=2)
    login(client, "librarian")
    client.post(
        "/librarian/loans/return",
        data={"loan_id": loan_id, "return_date": return_date.isoformat()},
    )
    fine = Fine.query.filter_by(loan_id=loan_id).first()
    assert fine is not None
    assert fine.amount == 2 * 5000


def test_return_before_loan_date_is_rejected(client, librarian, member, book):
    loan = make_loan(member, book)
    loan_id = loan.id
    login(client, "librarian")
    response = client.post(
        "/librarian/loans/return",
        data={
            "loan_id": loan_id,
            "return_date": (date.today() - timedelta(days=30)).isoformat(),
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "قبل از تاریخ امانت".encode() in response.data
    assert db.session.get(Loan, loan_id).status == "active"


def test_loan_filter_tabs(client, librarian, member, book):
    make_overdue_loan(member, book, overdue_days=5)
    login(client, "librarian")
    assert client.get("/librarian/loans?status=overdue").status_code == 200
    assert client.get("/librarian/loans?status=returned").status_code == 200
    assert client.get("/librarian/loans?status=all").status_code == 200
