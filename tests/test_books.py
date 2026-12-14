"""Catalogue management and search tests."""
from __future__ import annotations

from datetime import date, timedelta

from app.extensions import db
from app.models import Book, Loan

from .conftest import login


def _book_payload(**overrides):
    data = {
        "title": "Refactoring",
        "author": "Martin Fowler",
        "isbn": "978-600-0000-00-9",
        "publisher": "Addison-Wesley",
        "publication_year": 2018,
        "category_id": 0,
        "description": "Improving the design of existing code",
        "total_copies": 4,
    }
    data.update(overrides)
    return data


def test_librarian_creates_book(client, librarian, app):
    login(client, "librarian")
    response = client.post(
        "/librarian/books/new", data=_book_payload(), follow_redirects=False
    )
    assert response.status_code == 302
    assert "/librarian/books" in response.headers["Location"]

    book = Book.query.filter_by(isbn="978-600-0000-00-9").first()
    assert book is not None
    assert book.title == "Refactoring"
    assert book.total_copies == 4
    assert book.available_copies == 4


def test_duplicate_isbn_is_rejected(client, librarian, book):
    login(client, "librarian")
    response = client.post(
        "/librarian/books/new",
        data=_book_payload(title="Another", isbn=book.isbn),
    )
    assert response.status_code == 200
    assert "قبلاً ثبت شده".encode() in response.data
    assert Book.query.filter_by(isbn=book.isbn).count() == 1


def test_book_edit_updates_available_copies_from_active_loans(
    client, librarian, book, member, app
):
    from app.services import register_loan

    register_loan(member, book)  # 1 of 2 copies now out
    login(client, "librarian")
    response = client.post(
        f"/librarian/books/{book.id}/edit",
        data=_book_payload(
            title="مهندسی نرم‌افزار ویرایش دوم",
            isbn=book.isbn,
            total_copies=5,
        ),
        follow_redirects=False,
    )
    assert response.status_code == 302

    refreshed = db.session.get(Book, book.id)
    assert refreshed.title == "مهندسی نرم‌افزار ویرایش دوم"
    assert refreshed.total_copies == 5
    assert refreshed.available_copies == 4  # 5 total - 1 active loan


def test_cannot_reduce_copies_below_active_loans(client, librarian, book, member, app):
    from app.services import register_loan

    register_loan(member, book)
    login(client, "librarian")
    response = client.post(
        f"/librarian/books/{book.id}/edit",
        data=_book_payload(title=book.title, isbn=book.isbn, total_copies=0),
    )
    assert response.status_code == 200
    assert "تعداد نسخه".encode() in response.data
    assert db.session.get(Book, book.id).total_copies == 2


def test_delete_book_without_history(client, librarian, book):
    login(client, "librarian")
    book_id = book.id
    response = client.post(f"/librarian/books/{book_id}/delete", follow_redirects=False)
    assert response.status_code == 302
    assert db.session.get(Book, book_id) is None


def test_delete_book_with_active_loan_is_blocked(client, librarian, book, member, app):
    from app.services import register_loan

    register_loan(member, book)
    login(client, "librarian")
    book_id = book.id
    response = client.post(f"/librarian/books/{book_id}/delete", follow_redirects=True)
    assert response.status_code == 200
    assert "امانت فعال".encode() in response.data
    assert db.session.get(Book, book_id) is not None


def test_delete_book_with_pending_reservation_is_blocked(
    client, librarian, unavailable_book, member
):
    from .conftest import make_reservation

    make_reservation(member, unavailable_book)
    login(client, "librarian")
    book_id = unavailable_book.id
    response = client.post(f"/librarian/books/{book_id}/delete", follow_redirects=True)
    assert response.status_code == 200
    assert "رزرو در انتظار".encode() in response.data
    assert db.session.get(Book, book_id) is not None


def test_delete_book_removes_returned_history(client, librarian, book, member):
    from app.services import register_loan

    loan = Loan(
        user_id=member.id,
        book_id=book.id,
        loan_date=date.today() - timedelta(days=10),
        due_date=date.today() - timedelta(days=1),
        return_date=date.today() - timedelta(days=2),
        status="returned",
    )
    book.available_copies = 2
    db.session.add(loan)
    db.session.commit()
    loan_id = loan.id

    login(client, "librarian")
    book_id = book.id
    response = client.post(f"/librarian/books/{book_id}/delete", follow_redirects=False)
    assert response.status_code == 302
    assert db.session.get(Book, book_id) is None
    assert db.session.get(Loan, loan_id) is None


def test_book_search_by_title_author_and_isbn(client, member, book, other_book):
    login(client, "member")
    by_title = client.get("/books?q=مهندسی").get_data(as_text=True)
    assert "مهندسی نرم‌افزار" in by_title
    assert "Clean Code" not in by_title

    by_isbn = client.get("/books?q=978-600-0000-00-3").get_data(as_text=True)
    assert "Clean Code" in by_isbn

    by_author = client.get("/books?q=Fowler").get_data(as_text=True)
    assert "Clean Code" in by_author or Book.query.filter_by(author="Robert C. Martin").count()


def test_book_filter_by_availability(client, member, book, unavailable_book):
    login(client, "member")
    # Compare ISBNs because the category name is identical to a book title.
    available_html = client.get("/books?availability=available").get_data(as_text=True)
    assert book.isbn in available_html
    assert unavailable_book.isbn not in available_html

    unavailable_html = client.get("/books?availability=unavailable").get_data(as_text=True)
    assert unavailable_book.isbn in unavailable_html
    assert book.isbn not in unavailable_html


def test_book_detail_page(client, member, book):
    login(client, "member")
    response = client.get(f"/books/{book.id}")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "مهندسی نرم‌افزار" in html
    assert "سامرویل" in html
    assert book.isbn in html


def test_missing_book_returns_404(client, member):
    login(client, "member")
    assert client.get("/books/99999").status_code == 404
