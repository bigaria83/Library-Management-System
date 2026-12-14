"""Librarian workspace: catalogue, members, circulation, reservations, fines."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, or_

from ..extensions import db
from ..forms import BookForm, CategoryForm, ConfirmForm, LoanForm, MemberForm, ReturnForm
from ..models import (
    FINE_PAID,
    LOAN_ACTIVE,
    LOAN_RETURNED,
    RESERVATION_CANCELLED,
    RESERVATION_FULFILLED,
    RESERVATION_PENDING,
    ROLE_ADMIN,
    Book,
    Category,
    Fine,
    Loan,
    Reservation,
    User,
)
from ..services import (
    library_stats,
    pay_fine,
    register_loan,
    register_return,
    validate_loan,
)
from ..utils import (
    dashboard_endpoint_for,
    delete_cover_image,
    format_jdate,
    role_required,
    save_cover_image,
)
from . import bp

STAFF_ROLES = (ROLE_ADMIN, "librarian")


@bp.before_request
def _guard():
    """Belt-and-braces guard; every view also uses @role_required."""
    from flask_login import current_user as _user

    if _user.is_authenticated and _user.role not in STAFF_ROLES:
        abort(403)


@bp.route("/")
@role_required(*STAFF_ROLES)
def dashboard():
    stats = library_stats()
    today = date.today()
    overdue_loans = (
        Loan.query.filter(Loan.status == LOAN_ACTIVE, Loan.due_date < today)
        .order_by(Loan.due_date.asc())
        .limit(6)
        .all()
    )
    recent_loans = Loan.query.order_by(Loan.created_at.desc()).limit(6).all()
    pending_reservations = (
        Reservation.query.filter_by(status=RESERVATION_PENDING)
        .order_by(Reservation.reservation_date.asc())
        .limit(5)
        .all()
    )
    unavailable_books = Book.query.filter(Book.available_copies <= 0).limit(5).all()
    return render_template(
        "librarian/dashboard.html",
        stats=stats,
        overdue_loans=overdue_loans,
        recent_loans=recent_loans,
        pending_reservations=pending_reservations,
        unavailable_books=unavailable_books,
        today=today,
    )


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------
@bp.route("/books")
@role_required(*STAFF_ROLES)
def books():
    page = request.args.get("page", 1, type=int)
    query_text = (request.args.get("q") or "").strip()
    category_id = request.args.get("category", type=int)
    availability = request.args.get("availability", "all")

    query = Book.query
    if query_text:
        like = f"%{query_text}%"
        query = query.filter(
            or_(
                Book.title.ilike(like),
                Book.author.ilike(like),
                Book.isbn.ilike(like),
                Book.publisher.ilike(like),
            )
        )
    if category_id:
        query = query.filter(Book.category_id == category_id)
    if availability == "available":
        query = query.filter(Book.available_copies > 0)
    elif availability == "unavailable":
        query = query.filter(Book.available_copies <= 0)

    pagination = query.order_by(Book.created_at.desc()).paginate(
        page=page, per_page=10, error_out=False
    )
    return render_template(
        "librarian/books.html",
        pagination=pagination,
        books=pagination.items,
        categories=Category.query.order_by(Category.name).all(),
        q=query_text,
        selected_category=category_id,
        availability=availability,
        action_form=ConfirmForm(),
        category_form=CategoryForm(),
    )


@bp.route("/books/new", methods=["GET", "POST"])
@role_required(*STAFF_ROLES)
def book_new():
    form = BookForm()
    form.category_id.choices = [(0, "بدون دسته‌بندی")] + [
        (category.id, category.name) for category in Category.query.order_by(Category.name)
    ]
    if form.validate_on_submit():
        try:
            cover_path = save_cover_image(form.cover.data)
        except ValueError as exc:
            flash(str(exc), "danger")
            return render_template("librarian/book_form.html", form=form, book=None)

        book = Book(
            title=form.title.data.strip(),
            author=form.author.data.strip(),
            isbn=form.isbn.data.strip(),
            publisher=(form.publisher.data or "").strip() or None,
            publication_year=form.publication_year.data,
            category_id=form.category_id.data or None,
            description=(form.description.data or "").strip() or None,
            total_copies=form.total_copies.data,
            available_copies=form.total_copies.data,
            cover_image=cover_path,
        )
        try:
            db.session.add(book)
            db.session.commit()
            flash(f"کتاب «{book.title}» با موفقیت ثبت شد.", "success")
            return redirect(url_for("librarian.books"))
        except Exception:
            db.session.rollback()
            delete_cover_image(cover_path)
            flash("ثبت کتاب انجام نشد. لطفاً اطلاعات را بررسی کنید.", "danger")
    return render_template("librarian/book_form.html", form=form, book=None)


@bp.route("/books/<int:book_id>/edit", methods=["GET", "POST"])
@role_required(*STAFF_ROLES)
def book_edit(book_id: int):
    book = db.session.get(Book, book_id)
    if book is None:
        abort(404)

    form = BookForm(obj=book)
    form.book = book
    form.category_id.choices = [(0, "بدون دسته‌بندی")] + [
        (category.id, category.name) for category in Category.query.order_by(Category.name)
    ]

    if request.method == "GET":
        form.category_id.data = book.category_id or 0

    if form.validate_on_submit():
        active_loans = book.active_loan_count
        new_cover = None
        if form.cover.data:
            try:
                new_cover = save_cover_image(form.cover.data)
            except ValueError as exc:
                flash(str(exc), "danger")
                return render_template("librarian/book_form.html", form=form, book=book)

        old_cover = book.cover_image
        book.title = form.title.data.strip()
        book.author = form.author.data.strip()
        book.isbn = form.isbn.data.strip()
        book.publisher = (form.publisher.data or "").strip() or None
        book.publication_year = form.publication_year.data
        book.category_id = form.category_id.data or None
        book.description = (form.description.data or "").strip() or None
        book.total_copies = form.total_copies.data
        book.available_copies = max(form.total_copies.data - active_loans, 0)
        if new_cover:
            book.cover_image = new_cover
        try:
            db.session.commit()
            if new_cover and old_cover:
                delete_cover_image(old_cover)
            flash("اطلاعات کتاب به‌روزرسانی شد.", "success")
            return redirect(url_for("librarian.books"))
        except Exception:
            db.session.rollback()
            if new_cover:
                delete_cover_image(new_cover)
            flash("به‌روزرسانی انجام نشد.", "danger")
    return render_template("librarian/book_form.html", form=form, book=book)


@bp.route("/books/<int:book_id>/delete", methods=["POST"])
@role_required(*STAFF_ROLES)
def book_delete(book_id: int):
    book = db.session.get(Book, book_id)
    if book is None:
        abort(404)
    form = ConfirmForm()
    if not form.validate_on_submit():
        flash("درخواست نامعتبر است.", "danger")
        return redirect(url_for("librarian.books"))

    if book.active_loan_count > 0:
        flash("این کتاب امانت فعال دارد و قابل حذف نیست.", "warning")
        return redirect(url_for("librarian.books"))
    if book.pending_reservation_count > 0:
        flash("این کتاب رزرو در انتظار دارد و قابل حذف نیست.", "warning")
        return redirect(url_for("librarian.books"))

    cover = book.cover_image
    try:
        # Remove the book's history (returned loans, fines and reservations) in
        # the same transaction; active loans / pending reservations were rejected.
        for loan in book.loans.all():
            if loan.fine is not None:
                db.session.delete(loan.fine)
            db.session.delete(loan)
        db.session.flush()
        for reservation in book.reservations.all():
            db.session.delete(reservation)
        db.session.flush()
        db.session.delete(book)
        db.session.commit()
        delete_cover_image(cover)
        flash("کتاب حذف شد.", "success")
    except Exception:
        db.session.rollback()
        flash("حذف کتاب انجام نشد.", "danger")
    return redirect(url_for("librarian.books"))


@bp.route("/categories", methods=["POST"])
@role_required(*STAFF_ROLES)
def category_create():
    form = CategoryForm()
    if form.validate_on_submit():
        db.session.add(
            Category(
                name=form.name.data.strip(),
                description=(form.description.data or "").strip() or None,
            )
        )
        db.session.commit()
        flash("دسته‌بندی جدید اضافه شد.", "success")
    else:
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")
    return redirect(url_for("librarian.books"))


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------
@bp.route("/members")
@role_required(*STAFF_ROLES)
def members():
    page = request.args.get("page", 1, type=int)
    query_text = (request.args.get("q") or "").strip()
    status = request.args.get("status", "all")

    query = User.query.filter_by(role="member")
    if query_text:
        like = f"%{query_text}%"
        query = query.filter(
            or_(
                User.first_name.ilike(like),
                User.last_name.ilike(like),
                User.username.ilike(like),
                User.email.ilike(like),
                User.membership_number.ilike(like),
                User.phone.ilike(like),
            )
        )
    if status == "active":
        query = query.filter(User.is_active.is_(True))
    elif status == "inactive":
        query = query.filter(User.is_active.is_(False))

    pagination = query.order_by(User.created_at.desc()).paginate(
        page=page, per_page=10, error_out=False
    )
    return render_template(
        "librarian/members.html",
        pagination=pagination,
        members=pagination.items,
        q=query_text,
        status=status,
        action_form=ConfirmForm(),
    )


@bp.route("/members/<int:user_id>/edit", methods=["GET", "POST"])
@role_required(*STAFF_ROLES)
def member_edit(user_id: int):
    user = db.session.get(User, user_id)
    if user is None or not user.is_member:
        abort(404)

    form = MemberForm(obj=user)
    form.user = user
    if form.validate_on_submit():
        user.first_name = form.first_name.data.strip()
        user.last_name = form.last_name.data.strip()
        user.email = form.email.data.strip().lower()
        user.phone = (form.phone.data or "").strip() or None
        user.is_active = bool(form.is_active.data)
        db.session.commit()
        flash("اطلاعات عضو به‌روزرسانی شد.", "success")
        return redirect(url_for("librarian.members"))
    return render_template("librarian/member_form.html", form=form, member=user)


@bp.route("/members/<int:user_id>/toggle", methods=["POST"])
@role_required(*STAFF_ROLES)
def member_toggle(user_id: int):
    user = db.session.get(User, user_id)
    if user is None or not user.is_member:
        abort(404)
    form = ConfirmForm()
    if not form.validate_on_submit():
        flash("درخواست نامعتبر است.", "danger")
        return redirect(url_for("librarian.members"))

    if user.active_loans_count > 0 and user.is_active:
        flash("این عضو امانت فعال دارد؛ ابتدا کتاب‌ها را بازگشت دهید.", "warning")
        return redirect(url_for("librarian.members"))

    user.is_active = not user.is_active
    db.session.commit()
    flash(
        f"حساب {user.full_name} {'فعال' if user.is_active else 'غیرفعال'} شد.",
        "success",
    )
    return redirect(url_for("librarian.members"))


# ---------------------------------------------------------------------------
# Circulation
# ---------------------------------------------------------------------------
def _find_member(value: str) -> User | None:
    value = (value or "").strip()
    if not value:
        return None
    return User.query.filter(
        or_(
            User.membership_number == value,
            func.lower(User.username) == value.lower(),
            func.lower(User.email) == value.lower(),
            User.phone == value,
        )
    ).first()


def _find_book(value: str) -> Book | None:
    value = (value or "").strip()
    if not value:
        return None
    if value.isdigit():
        book = db.session.get(Book, int(value))
        if book is not None:
            return book
    book = Book.query.filter(func.lower(Book.isbn) == value.lower()).first()
    if book is not None:
        return book
    return Book.query.filter(Book.title.ilike(f"%{value}%")).order_by(Book.title).first()


@bp.route("/loans", methods=["GET", "POST"])
@role_required(*STAFF_ROLES)
def loans():
    loan_form = LoanForm()
    return_form = ReturnForm()
    prefill_member = request.args.get("member", "")

    if request.method == "GET" and prefill_member:
        loan_form.member.data = prefill_member

    # Every POST to this endpoint comes from the loan form; do not rely on the
    # submit button's value (it may be omitted when the form is submitted with
    # Enter or when JS disables the button before serialisation).
    if request.method == "POST" and loan_form.validate_on_submit():
        member = _find_member(loan_form.member.data)
        book = _find_book(loan_form.book.data)
        if member is None:
            flash("عضوی با این مشخصات پیدا نشد.", "danger")
        elif not member.is_member:
            flash("امانت فقط برای اعضا قابل ثبت است.", "danger")
        elif book is None:
            flash("کتابی با این مشخصات پیدا نشد.", "danger")
        else:
            error = validate_loan(member, book)
            if error:
                flash(error, "warning")
            else:
                try:
                    loan = register_loan(member, book, due_date=loan_form.due_date.data)
                    flash(
                        f"امانت «{book.title}» برای {member.full_name} ثبت شد. "
                        f"سررسید: {format_jdate(loan.due_date)}",
                        "success",
                    )
                    return redirect(url_for("librarian.loans"))
                except ValueError as exc:
                    flash(str(exc), "danger")

    page = request.args.get("page", 1, type=int)
    status = request.args.get("status", "active")
    query = Loan.query
    if status == "active":
        query = query.filter(Loan.status == LOAN_ACTIVE)
    elif status == "overdue":
        query = query.filter(Loan.status == LOAN_ACTIVE, Loan.due_date < date.today())
    elif status == "returned":
        query = query.filter(Loan.status == LOAN_RETURNED)

    pagination = query.order_by(Loan.loan_date.desc(), Loan.id.desc()).paginate(
        page=page, per_page=12, error_out=False
    )
    active_members = (
        User.query.filter_by(role="member", is_active=True).order_by(User.username).limit(200).all()
    )
    available_books = (
        Book.query.filter(Book.available_copies > 0).order_by(Book.title).limit(200).all()
    )
    stats = library_stats()
    return render_template(
        "librarian/loans.html",
        loan_form=loan_form,
        return_form=return_form,
        pagination=pagination,
        loans=pagination.items,
        status=status,
        active_members=active_members,
        available_books=available_books,
        stats=stats,
        today=date.today(),
        action_form=ConfirmForm(),
    )


@bp.route("/loans/<int:loan_id>/return", methods=["POST"])
@role_required(*STAFF_ROLES)
def loan_return(loan_id: int):
    loan = db.session.get(Loan, loan_id)
    if loan is None:
        abort(404)
    form = ConfirmForm()
    if not form.validate_on_submit():
        flash("درخواست نامعتبر است.", "danger")
        return redirect(url_for("librarian.loans"))

    try:
        loan, fine = register_return(loan, return_date=date.today())
        if fine is not None:
            flash(
                f"کتاب بازگشت داده شد. جریمه دیرکرد {fine.amount:,} تومان ثبت شد.",
                "warning",
            )
        else:
            flash("کتاب با موفقیت بازگشت داده شد.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("librarian.loans"))


@bp.route("/loans/return", methods=["POST"])
@role_required(*STAFF_ROLES)
def return_by_id():
    form = ReturnForm()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")
        return redirect(url_for("librarian.loans"))

    loan = db.session.get(Loan, form.loan_id.data)
    if loan is None:
        flash("امانتی با این شناسه پیدا نشد.", "danger")
        return redirect(url_for("librarian.loans"))
    return_date = form.return_date.data or date.today()
    try:
        loan, fine = register_return(loan, return_date=return_date)
        if fine is not None:
            flash(
                f"بازگشت ثبت شد. جریمه دیرکرد {fine.amount:,} تومان برای "
                f"{loan.user.full_name} در نظر گرفته شد.",
                "warning",
            )
        else:
            flash("بازگشت کتاب با موفقیت ثبت شد.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("librarian.loans"))


# ---------------------------------------------------------------------------
# Reservations
# ---------------------------------------------------------------------------
@bp.route("/reservations")
@role_required(*STAFF_ROLES)
def reservations():
    page = request.args.get("page", 1, type=int)
    status = request.args.get("status", RESERVATION_PENDING)
    query = Reservation.query
    if status != "all":
        query = query.filter(Reservation.status == status)
    pagination = query.order_by(Reservation.reservation_date.asc()).paginate(
        page=page, per_page=15, error_out=False
    )
    return render_template(
        "librarian/reservations.html",
        pagination=pagination,
        reservations=pagination.items,
        status=status,
        action_form=ConfirmForm(),
    )


@bp.route("/reservations/<int:reservation_id>/<string:action>", methods=["POST"])
@role_required(*STAFF_ROLES)
def reservation_update(reservation_id: int, action: str):
    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None:
        abort(404)
    form = ConfirmForm()
    if not form.validate_on_submit():
        flash("درخواست نامعتبر است.", "danger")
        return redirect(url_for("librarian.reservations"))

    if action not in {"fulfill", "cancel"}:
        abort(404)
    if reservation.status != RESERVATION_PENDING:
        flash("فقط رزروهای در انتظار قابل تغییر هستند.", "warning")
        return redirect(url_for("librarian.reservations"))

    reservation.status = (
        RESERVATION_FULFILLED if action == "fulfill" else RESERVATION_CANCELLED
    )
    db.session.commit()
    flash("وضعیت رزرو به‌روزرسانی شد.", "success")
    return redirect(url_for("librarian.reservations"))


# ---------------------------------------------------------------------------
# Fines
# ---------------------------------------------------------------------------
@bp.route("/fines")
@role_required(*STAFF_ROLES)
def fines():
    page = request.args.get("page", 1, type=int)
    status = request.args.get("status", "unpaid")
    query = Fine.query
    if status != "all":
        query = query.filter(Fine.status == status)
    pagination = query.order_by(Fine.created_at.desc()).paginate(
        page=page, per_page=15, error_out=False
    )
    totals = {
        "unpaid": db.session.query(func.coalesce(func.sum(Fine.amount), 0))
        .filter(Fine.status != FINE_PAID)
        .scalar()
        or 0,
        "paid": db.session.query(func.coalesce(func.sum(Fine.amount), 0))
        .filter(Fine.status == FINE_PAID)
        .scalar()
        or 0,
    }
    return render_template(
        "librarian/fines.html",
        pagination=pagination,
        fines=pagination.items,
        status=status,
        totals=totals,
        action_form=ConfirmForm(),
    )


@bp.route("/fines/<int:fine_id>/pay", methods=["POST"])
@role_required(*STAFF_ROLES)
def fine_pay(fine_id: int):
    fine = db.session.get(Fine, fine_id)
    if fine is None:
        abort(404)
    form = ConfirmForm()
    if not form.validate_on_submit():
        flash("درخواست نامعتبر است.", "danger")
        return redirect(url_for("librarian.fines"))
    try:
        pay_fine(fine)
        flash(f"پرداخت جریمه {fine.amount:,} تومان ثبت شد.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("librarian.fines"))


__all__ = ["bp", "STAFF_ROLES"]
