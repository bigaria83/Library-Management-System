"""Database bootstrap + demo data.

Run ``python run.py --init`` (or ``flask --app run.py seed``) to populate a new
database. The demo accounts are documented in README.md and are intended for
development only.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from .extensions import db
from .models import (
    FINE_PAID,
    FINE_UNPAID,
    LOAN_ACTIVE,
    LOAN_RETURNED,
    RESERVATION_PENDING,
    ROLE_ADMIN,
    ROLE_LIBRARIAN,
    ROLE_MEMBER,
    Book,
    Category,
    Fine,
    Loan,
    Reservation,
    Setting,
    User,
)
from .services import ensure_default_settings, get_int_setting


CATEGORIES = [
    ("کامپیوتر", "کتاب‌های عمومی حوزه فناوری اطلاعات و کامپیوتر"),
    ("برنامه‌نویسی", "زبان‌ها و مبانی برنامه‌نویسی"),
    ("مهندسی نرم‌افزار", "تحلیل، طراحی و توسعه نرم‌افزار"),
    ("پایگاه داده", "طراحی و مدیریت پایگاه داده"),
    ("شبکه", "شبکه‌های کامپیوتری و امنیت"),
    ("هوش مصنوعی", "یادگیری ماشین و هوش مصنوعی"),
    ("ریاضیات", "ریاضیات عمومی و گسسته"),
    ("مدیریت", "مدیریت و کارآفرینی"),
]

BOOKS = [
    {
        "title": "مهندسی نرم‌افزار",
        "author": "راجر اس. پرسمن",
        "isbn": "978-600-1234-01-1",
        "publisher": "انتشارات دانشگاهی",
        "publication_year": 2024,
        "category": "مهندسی نرم‌افزار",
        "description": "مرجع کامل مهندسی نرم‌افزار شامل تحلیل نیازمندی‌ها، طراحی معماری، آزمون و نگهداری نرم‌افزار.",
        "total_copies": 4,
        "cover": "images/covers/software-engineering-persian.jpg",
    },
    {
        "title": "Clean Code",
        "author": "Robert C. Martin",
        "isbn": "978-600-1234-02-8",
        "publisher": "Prentice Hall",
        "publication_year": 2020,
        "category": "برنامه‌نویسی",
        "description": "اصول نوشتن کد تمیز، خوانا و قابل نگهداری به همراه مثال‌های عملی.",
        "total_copies": 3,
        "cover": "images/covers/clean-code.jpg",
    },
    {
        "title": "Python مقدماتی",
        "author": "محمد رضایی",
        "isbn": "978-600-1234-03-5",
        "publisher": "انتشارات فنی",
        "publication_year": 2023,
        "category": "برنامه‌نویسی",
        "description": "آموزش گام‌به‌گام زبان پایتون از نصب تا ساخت نخستین پروژه‌های کاربردی.",
        "total_copies": 5,
        "cover": "images/covers/python.jpg",
    },
    {
        "title": "مبانی پایگاه داده",
        "author": "آبراهام سیلبرشاتز",
        "isbn": "978-600-1234-04-2",
        "publisher": "انتشارات دانشگاهی",
        "publication_year": 2021,
        "category": "پایگاه داده",
        "description": "مفاهیم مدل رابطه‌ای، نرمال‌سازی و طراحی پایگاه داده همراه با تمرین‌های عملی.",
        "total_copies": 2,
        "cover": "images/covers/database-foundations.jpg",
    },
    {
        "title": "طراحی الگوریتم‌ها",
        "author": "توماس اچ. کورمن",
        "isbn": "978-600-1234-05-9",
        "publisher": "انتشارات علمی",
        "publication_year": 2019,
        "category": "کامپیوتر",
        "description": "مبانی تحلیل الگوریتم‌ها، ساختمان داده‌ها و روش‌های طراحی الگوریتم.",
        "total_copies": 3,
    },
    {
        "title": "هوش مصنوعی: رویکردی نوین",
        "author": "استوارت راسل",
        "isbn": "978-600-1234-06-6",
        "publisher": "انتشارات دانشگاهی",
        "publication_year": 2022,
        "category": "هوش مصنوعی",
        "description": "مروری جامع بر جستجو، یادگیری ماشین، پردازش زبان و سیستم‌های هوشمند.",
        "total_copies": 2,
    },
    {
        "title": "شبکه‌های کامپیوتری",
        "author": "اندرو اس. تننباوم",
        "isbn": "978-600-1234-07-3",
        "publisher": "انتشارات فنی",
        "publication_year": 2018,
        "category": "شبکه",
        "description": "اصول لایه‌بندی شبکه، پروتکل‌های اینترنت و امنیت ارتباطات.",
        "total_copies": 3,
    },
    {
        "title": "ریاضیات گسسته",
        "author": "کنت اچ. روزن",
        "isbn": "978-600-1234-08-0",
        "publisher": "انتشارات علمی",
        "publication_year": 2017,
        "category": "ریاضیات",
        "description": "منطق، مجموعه‌ها، روابط، ترکیبات و کاربردهای آن‌ها در علوم کامپیوتر.",
        "total_copies": 4,
    },
    {
        "title": "طراحی نرم‌افزار",
        "author": "دیوید بودری",
        "isbn": "978-600-1234-09-7",
        "publisher": "انتشارات دانشگاهی",
        "publication_year": 2020,
        "category": "مهندسی نرم‌افزار",
        "description": "الگوهای طراحی شیءگرا و اصول SOLID در ساخت نرم‌افزارهای مقیاس‌پذیر.",
        "total_copies": 1,
        "cover": "images/covers/software-design.png",
    },
    {
        "title": "اصول مدیریت پروژه",
        "author": "کتی شوالب",
        "isbn": "978-600-1234-10-3",
        "publisher": "انتشارات مدیریت",
        "publication_year": 2021,
        "category": "مدیریت",
        "description": "مدیریت زمان، هزینه، ریسک و تیم در پروژه‌های نرم‌افزاری.",
        "total_copies": 3,
    },
    {
        "title": "طراحی پایگاه داده",
        "author": "مایکل هرناندز",
        "isbn": "978-600-1234-11-0",
        "publisher": "انتشارات فنی",
        "publication_year": 2019,
        "category": "پایگاه داده",
        "description": "طراحی اصولی پایگاه داده از مدل‌سازی مفهومی تا پیاده‌سازی جداول و نرمال‌سازی.",
        "total_copies": 2,
        "cover": "images/covers/database.jpg",
    },
    {
        "title": "آموزش پایتون در ۷ روز",
        "author": "مت هریسون",
        "isbn": "978-600-1234-12-7",
        "publisher": "انتشارات فنی",
        "publication_year": 2022,
        "category": "برنامه‌نویسی",
        "description": "یادگیری سریع پایتون با تمرین‌های روزانه و پروژه‌های کوچک کاربردی.",
        "total_copies": 2,
        "cover": "images/covers/python-beginner.png",
    },
]

USERS = [
    {
        "first_name": "مدیر",
        "last_name": "سیستم",
        "username": "admin",
        "email": "admin@damavand.ac.ir",
        "phone": "09120000001",
        "password": "admin123",
        "role": ROLE_ADMIN,
        "membership_number": "MEM-1405-0001",
    },
    {
        "first_name": "مریم",
        "last_name": "کریمی",
        "username": "librarian",
        "email": "librarian@damavand.ac.ir",
        "phone": "09120000002",
        "password": "lib12345",
        "role": ROLE_LIBRARIAN,
        "membership_number": "MEM-1405-0002",
    },
    {
        "first_name": "علی",
        "last_name": "محمدی",
        "username": "member",
        "email": "member@damavand.ac.ir",
        "phone": "09120000003",
        "password": "member123",
        "role": ROLE_MEMBER,
        "membership_number": "MEM-1405-0003",
    },
    {
        "first_name": "سارا",
        "last_name": "احمدی",
        "username": "sara",
        "email": "sara@damavand.ac.ir",
        "phone": "09120000004",
        "password": "member123",
        "role": ROLE_MEMBER,
        "membership_number": "MEM-1405-0004",
    },
    {
        "first_name": "رضا",
        "last_name": "نوری",
        "username": "reza",
        "email": "reza@damavand.ac.ir",
        "phone": "09120000005",
        "password": "member123",
        "role": ROLE_MEMBER,
        "membership_number": "MEM-1405-0005",
    },
    {
        "first_name": "مینا",
        "last_name": "صادقی",
        "username": "mina",
        "email": "mina@damavand.ac.ir",
        "phone": "09120000006",
        "password": "member123",
        "role": ROLE_MEMBER,
        "membership_number": "MEM-1405-0006",
    },
]


def _create_users() -> dict[str, User]:
    users: dict[str, User] = {}
    for data in USERS:
        user = User(
            first_name=data["first_name"],
            last_name=data["last_name"],
            username=data["username"],
            email=data["email"],
            phone=data["phone"],
            role=data["role"],
            membership_number=data["membership_number"],
            is_active=True,
        )
        user.set_password(data["password"])
        db.session.add(user)
        users[data["username"]] = user
    db.session.flush()
    return users


def _create_catalog() -> dict[str, Book]:
    categories: dict[str, Category] = {}
    for name, description in CATEGORIES:
        category = Category(name=name, description=description)
        db.session.add(category)
        categories[name] = category
    db.session.flush()

    books: dict[str, Book] = {}
    for data in BOOKS:
        book = Book(
            title=data["title"],
            author=data["author"],
            isbn=data["isbn"],
            publisher=data["publisher"],
            publication_year=data["publication_year"],
            category=categories[data["category"]],
            description=data["description"],
            total_copies=data["total_copies"],
            available_copies=data["total_copies"],
            cover_image=data.get("cover"),
        )
        db.session.add(book)
        books[data["title"]] = book
    db.session.flush()
    return books


def _seed_loans(users: dict[str, User], books: dict[str, Book]) -> None:
    today = date.today()

    def make_loan(username, title, days_ago, returned=False, return_after=None):
        user, book = users[username], books[title]
        loan_date = today - timedelta(days=days_ago)
        due_date = loan_date + timedelta(days=14)
        loan = Loan(
            user_id=user.id,
            book_id=book.id,
            loan_date=loan_date,
            due_date=due_date,
            status=LOAN_ACTIVE,
        )
        book.available_copies = max(book.available_copies - 1, 0)
        db.session.add(loan)
        db.session.flush()
        if returned:
            loan.return_date = loan_date + timedelta(days=return_after or days_ago // 2)
            loan.status = LOAN_RETURNED
            book.available_copies = min(book.available_copies + 1, book.total_copies)
            overdue_days = (loan.return_date - loan.due_date).days
            if overdue_days > 0:
                db.session.add(
                    Fine(
                        user_id=user.id,
                        loan_id=loan.id,
                        amount=overdue_days * get_int_setting("daily_fine", 5000),
                        status=FINE_PAID if username != "sara" else FINE_UNPAID,
                        paid_at=datetime.utcnow() if username != "sara" else None,
                    )
                )
        return loan

    # Active loans (one overdue to demonstrate the overdue state).
    make_loan("member", "Clean Code", 5)
    make_loan("member", "Python مقدماتی", 25)  # overdue
    make_loan("sara", "مهندسی نرم‌افزار", 3)
    make_loan("reza", "شبکه‌های کامپیوتری", 9)
    make_loan("mina", "ریاضیات گسسته", 12)

    # History: returned loans, one of them with an overdue fine.
    make_loan("member", "مبانی پایگاه داده", 60, returned=True, return_after=20)
    make_loan("sara", "طراحی الگوریتم‌ها", 90, returned=True, return_after=10)
    make_loan("reza", "هوش مصنوعی: رویکردی نوین", 120, returned=True, return_after=40)

    # Keep one title fully checked out so the reservation flow can be demoed.
    make_loan("sara", "طراحی نرم‌افزار", 2)

    # Reservations for the unavailable book.
    db.session.flush()
    reserved_book = books["طراحی نرم‌افزار"]
    db.session.add(
        Reservation(
            user_id=users["member"].id,
            book_id=reserved_book.id,
            reservation_date=today - timedelta(days=2),
            status=RESERVATION_PENDING,
        )
    )
    db.session.add(
        Reservation(
            user_id=users["mina"].id,
            book_id=reserved_book.id,
            reservation_date=today - timedelta(days=1),
            status=RESERVATION_PENDING,
        )
    )


def seed_database(reset: bool = False) -> None:
    """Create schema and fill it with demo data."""
    if reset:
        db.drop_all()
    db.create_all()
    ensure_default_settings()

    if User.query.first() is not None and not reset:
        return

    if reset:
        # Ensure a clean slate even if foreign rows were left behind.
        Fine.query.delete()
        Loan.query.delete()
        Reservation.query.delete()
        Book.query.delete()
        Category.query.delete()
        User.query.delete()
        Setting.query.delete()
        db.session.commit()
        ensure_default_settings()

    users = _create_users()
    books = _create_catalog()
    db.session.flush()
    _seed_loans(users, books)
    db.session.commit()


def ensure_database() -> None:
    """Idempotent bootstrap used by ``python run.py``."""
    from .models import User as _User

    db.create_all()
    ensure_default_settings()
    if _User.query.count() == 0:
        seed_database(reset=False)
