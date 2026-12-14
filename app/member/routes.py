"""Member-facing pages: homepage, catalogue, book details, personal dashboard."""
from __future__ import annotations

from datetime import date

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, or_

from ..extensions import db
from ..forms import ConfirmForm
from ..models import (
    LOAN_ACTIVE,
    LOAN_RETURNED,
    RESERVATION_PENDING,
    Book,
    Category,
    Fine,
    Loan,
    Reservation,
)
from ..services import cancel_reservation, create_reservation, validate_reservation
from ..utils import dashboard_endpoint_for, role_required
from . import bp


@bp.route("/")
@login_required
def home():
    if not current_user.is_member:
        return redirect(url_for(dashboard_endpoint_for(current_user)))

    today = date.today()
    featured = (
        Book.query.filter(Book.available_copies > 0, Book.cover_image.isnot(None))
        .order_by(func.random())
        .limit(4)
        .all()
    )
    if len(featured) < 4:
        extra = (
            Book.query.filter(Book.available_copies > 0, Book.id.notin_([b.id for b in featured]))
            .order_by(Book.created_at.desc())
            .limit(4 - len(featured))
            .all()
        )
        featured.extend(extra)

    recent_books = Book.query.order_by(Book.created_at.desc()).limit(4).all()
    categories = (
        db.session.query(Category, func.count(Book.id))
        .outerjoin(Book, Book.category_id == Category.id)
        .group_by(Category.id)
        .order_by(func.count(Book.id).desc())
        .all()
    )
    active_loans = current_user.active_loans
    overdue = [loan for loan in active_loans if loan.due_date < today]
    stats = {
        "active_loans": len(active_loans),
        "reservations": len(current_user.pending_reservations),
        "fines": current_user.unpaid_fine_total,
        "overdue": len(overdue),
    }
    return render_template(
        "member/home.html",
        featured=featured,
        recent_books=recent_books,
        categories=categories,
        stats=stats,
    )


@bp.route("/books")
@login_required
def books():
    page = request.args.get("page", 1, type=int)
    query_text = (request.args.get("q") or "").strip()
    category_id = request.args.get("category", type=int)
    availability = request.args.get("availability", "all")
    sort = request.args.get("sort", "newest")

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

    if sort == "title":
        query = query.order_by(Book.title.asc())
    elif sort == "author":
        query = query.order_by(Book.author.asc())
    else:
        query = query.order_by(Book.created_at.desc())

    pagination = query.paginate(page=page, per_page=9, error_out=False)
    categories = Category.query.order_by(Category.name).all()
    my_reservations = {
        reservation.book_id
        for reservation in current_user.reservations.filter_by(status=RESERVATION_PENDING).all()
    }
    return render_template(
        "member/books.html",
        pagination=pagination,
        books=pagination.items,
        categories=categories,
        q=query_text,
        selected_category=category_id,
        availability=availability,
        sort=sort,
        my_reservations=my_reservations,
        action_form=ConfirmForm(),
    )


@bp.route("/books/<int:book_id>")
@login_required
def book_detail(book_id: int):
    book = db.session.get(Book, book_id)
    if book is None:
        abort(404)

    pending = None
    if current_user.is_authenticated:
        pending = Reservation.query.filter_by(
            user_id=current_user.id, book_id=book.id, status=RESERVATION_PENDING
        ).first()

    related = (
        Book.query.filter(
            Book.category_id == book.category_id, Book.id != book.id
        )
        .order_by(func.random())
        .limit(4)
        .all()
        if book.category_id
        else []
    )
    can_reserve = (
        current_user.is_member and not book.is_available and pending is None
    )
    return render_template(
        "member/book_detail.html",
        book=book,
        pending=pending,
        related=related,
        can_reserve=can_reserve,
        action_form=ConfirmForm(),
    )


@bp.route("/books/<int:book_id>/reserve", methods=["POST"])
@role_required("member")
def reserve(book_id: int):
    book = db.session.get(Book, book_id)
    if book is None:
        abort(404)
    form = ConfirmForm()
    if not form.validate_on_submit():
        flash("درخواست نامعتبر است. دوباره تلاش کنید.", "danger")
        return redirect(url_for("member.book_detail", book_id=book.id))

    error = validate_reservation(current_user, book)
    if error:
        flash(error, "warning")
    else:
        try:
            create_reservation(current_user, book)
            flash("کتاب با موفقیت رزرو شد. هنگام آماده‌شدن اطلاع‌رسانی می‌شود.", "success")
        except ValueError as exc:
            flash(str(exc), "danger")
    return redirect(url_for("member.book_detail", book_id=book.id))


@bp.route("/member/dashboard")
@role_required("member")
def dashboard():
    today = date.today()
    loans = (
        current_user.loans.order_by(Loan.loan_date.desc()).all()
    )
    active = [loan for loan in loans if loan.status == LOAN_ACTIVE]
    returned = [loan for loan in loans if loan.status == LOAN_RETURNED]
    overdue = [loan for loan in active if loan.due_date < today]
    reservations = current_user.reservations.order_by(
        Reservation.reservation_date.desc()
    ).all()
    fines = current_user.fines.order_by(Fine.created_at.desc()).all()
    summary = {
        "total": len(loans),
        "active": len(active),
        "returned": len(returned),
        "overdue": len(overdue),
        "unpaid": current_user.unpaid_fine_total,
        "reservations": len([r for r in reservations if r.status == RESERVATION_PENDING]),
    }
    return render_template(
        "member/dashboard.html",
        loans=loans,
        active_loans=active,
        returned_loans=returned,
        overdue_loans=overdue,
        reservations=reservations,
        fines=fines,
        summary=summary,
        today=today,
        action_form=ConfirmForm(),
    )


@bp.route("/member/reservations/<int:reservation_id>/cancel", methods=["POST"])
@role_required("member")
def cancel_my_reservation(reservation_id: int):
    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None:
        abort(404)
    if reservation.user_id != current_user.id:
        abort(403)
    form = ConfirmForm()
    if not form.validate_on_submit():
        flash("درخواست نامعتبر است.", "danger")
        return redirect(url_for("member.dashboard"))
    try:
        cancel_reservation(reservation, current_user)
        flash("رزرو لغو شد.", "info")
    except (ValueError, PermissionError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("member.dashboard") + "#reservations")


__all__ = ["bp", "LOAN_RETURNED", "RESERVATION_PENDING"]
