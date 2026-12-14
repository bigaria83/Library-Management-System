"""Administrator area: dashboards, user management, reports and settings."""
from __future__ import annotations

from datetime import date

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, or_

from ..extensions import db
from ..forms import ConfirmForm, SettingsForm, UserForm
from ..models import (
    FINE_UNPAID,
    LOAN_ACTIVE,
    RESERVATION_PENDING,
    ROLE_ADMIN,
    ROLE_LIBRARIAN,
    ROLE_MEMBER,
    Book,
    Fine,
    Loan,
    Reservation,
    User,
)
from ..services import (
    category_stats,
    library_stats,
    load_settings,
    monthly_loans,
    set_setting,
)
from ..utils import generate_membership_number, role_required
from . import bp


@bp.before_request
def _admin_only():
    from flask_login import current_user as _user

    if _user.is_authenticated and _user.role != ROLE_ADMIN:
        abort(403)


@bp.route("/")
@role_required(ROLE_ADMIN)
def dashboard():
    stats = library_stats()
    chart = monthly_loans(8)
    categories = category_stats()
    recent_users = User.query.order_by(User.created_at.desc()).limit(5).all()
    overdue = (
        Loan.query.filter(Loan.status == LOAN_ACTIVE, Loan.due_date < date.today())
        .order_by(Loan.due_date.asc())
        .limit(6)
        .all()
    )
    unpaid_fines = (
        Fine.query.filter_by(status=FINE_UNPAID).order_by(Fine.created_at.desc()).limit(6).all()
    )
    return render_template(
        "admin/dashboard.html",
        stats=stats,
        chart=chart,
        categories=categories,
        recent_users=recent_users,
        overdue=overdue,
        unpaid_fines=unpaid_fines,
        today=date.today(),
    )


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
@bp.route("/users")
@role_required(ROLE_ADMIN)
def users():
    page = request.args.get("page", 1, type=int)
    query_text = (request.args.get("q") or "").strip()
    role = request.args.get("role", "all")
    status = request.args.get("status", "all")

    query = User.query
    if query_text:
        like = f"%{query_text}%"
        query = query.filter(
            or_(
                User.first_name.ilike(like),
                User.last_name.ilike(like),
                User.username.ilike(like),
                User.email.ilike(like),
                User.membership_number.ilike(like),
            )
        )
    if role != "all":
        query = query.filter(User.role == role)
    if status == "active":
        query = query.filter(User.is_active.is_(True))
    elif status == "inactive":
        query = query.filter(User.is_active.is_(False))

    pagination = query.order_by(User.created_at.desc()).paginate(
        page=page, per_page=12, error_out=False
    )
    return render_template(
        "admin/users.html",
        pagination=pagination,
        users=pagination.items,
        q=query_text,
        role=role,
        status=status,
        action_form=ConfirmForm(),
    )


@bp.route("/users/new", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def user_new():
    form = UserForm()
    form.require_password = True
    if form.validate_on_submit():
        user = User(
            first_name=form.first_name.data.strip(),
            last_name=form.last_name.data.strip(),
            username=form.username.data.strip(),
            email=form.email.data.strip().lower(),
            phone=(form.phone.data or "").strip() or None,
            role=form.role.data,
            is_active=bool(form.is_active.data),
            membership_number=generate_membership_number(),
        )
        user.set_password(form.password.data)
        try:
            db.session.add(user)
            db.session.commit()
            flash(f"کاربر «{user.full_name}» ساخته شد.", "success")
            return redirect(url_for("admin.users"))
        except Exception:
            db.session.rollback()
            flash("ایجاد کاربر انجام نشد.", "danger")
    return render_template("admin/user_form.html", form=form, user=None)


@bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def user_edit(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    form = UserForm(obj=user)
    form.user = user
    if request.method == "GET":
        form.is_active.data = user.is_active

    if form.validate_on_submit():
        if user.id == current_user.id and form.role.data != ROLE_ADMIN:
            flash("نمی‌توانید نقش حساب خودتان را تغییر دهید.", "danger")
            return render_template("admin/user_form.html", form=form, user=user)
        if user.id == current_user.id and not form.is_active.data:
            flash("نمی‌توانید حساب خودتان را غیرفعال کنید.", "danger")
            return render_template("admin/user_form.html", form=form, user=user)

        user.first_name = form.first_name.data.strip()
        user.last_name = form.last_name.data.strip()
        user.username = form.username.data.strip()
        user.email = form.email.data.strip().lower()
        user.phone = (form.phone.data or "").strip() or None
        user.role = form.role.data
        user.is_active = bool(form.is_active.data)
        if form.password.data:
            user.set_password(form.password.data)
        db.session.commit()
        flash("اطلاعات کاربر به‌روزرسانی شد.", "success")
        return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form, user=user)


@bp.route("/users/<int:user_id>/toggle", methods=["POST"])
@role_required(ROLE_ADMIN)
def user_toggle(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    form = ConfirmForm()
    if not form.validate_on_submit():
        flash("درخواست نامعتبر است.", "danger")
        return redirect(url_for("admin.users"))
    if user.id == current_user.id:
        flash("حساب خودتان را نمی‌توانید غیرفعال کنید.", "warning")
        return redirect(url_for("admin.users"))

    user.is_active = not user.is_active
    db.session.commit()
    flash(
        f"حساب {user.full_name} {'فعال' if user.is_active else 'غیرفعال'} شد.", "success"
    )
    return redirect(url_for("admin.users"))


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------
@bp.route("/reports")
@role_required(ROLE_ADMIN)
def reports():
    stats = library_stats()
    chart = monthly_loans(12)
    categories = category_stats()
    top_books = (
        db.session.query(Book, func.count(Loan.id).label("loans"))
        .outerjoin(Loan, Loan.book_id == Book.id)
        .group_by(Book.id)
        .order_by(func.count(Loan.id).desc())
        .limit(8)
        .all()
    )
    top_members = (
        db.session.query(User, func.count(Loan.id).label("loans"))
        .join(Loan, Loan.user_id == User.id)
        .filter(User.role == ROLE_MEMBER)
        .group_by(User.id)
        .order_by(func.count(Loan.id).desc())
        .limit(8)
        .all()
    )
    overdue = (
        Loan.query.filter(Loan.status == LOAN_ACTIVE, Loan.due_date < date.today())
        .order_by(Loan.due_date.asc())
        .all()
    )
    fines = {
        "unpaid_amount": stats["unpaid_fines_total"],
        "unpaid_count": stats["unpaid_fines_count"],
        "paid_amount": stats["paid_fines_total"],
        "paid_count": Fine.query.filter_by(status="paid").count(),
    }
    reservations_by_status = (
        db.session.query(Reservation.status, func.count(Reservation.id))
        .group_by(Reservation.status)
        .all()
    )
    return render_template(
        "admin/reports.html",
        stats=stats,
        chart=chart,
        categories=categories,
        top_books=top_books,
        top_members=top_members,
        overdue=overdue,
        fines=fines,
        reservations_by_status=reservations_by_status,
        today=date.today(),
    )


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
@bp.route("/settings", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def settings():
    current = load_settings()
    form = SettingsForm()
    if request.method == "GET":
        form.library_name.data = current.get("library_name")
        form.library_subtitle.data = current.get("library_subtitle")
        form.library_email.data = current.get("library_email")
        form.library_phone.data = current.get("library_phone")
        form.library_address.data = current.get("library_address")
        form.borrow_days.data = current.get("borrow_days")
        form.max_active_loans.data = current.get("max_active_loans")
        form.daily_fine.data = current.get("daily_fine")

    if form.validate_on_submit():
        for key in (
            "library_name",
            "library_subtitle",
            "library_email",
            "library_phone",
            "library_address",
            "borrow_days",
            "max_active_loans",
            "daily_fine",
        ):
            value = getattr(form, key).data
            set_setting(key, value if value is not None else "")
        db.session.commit()
        flash("تنظیمات با موفقیت ذخیره شد.", "success")
        return redirect(url_for("admin.settings"))

    return render_template(
        "admin/settings.html",
        form=form,
        current=current,
        counts={
            "users": User.query.count(),
            "books": Book.query.count(),
            "loans": Loan.query.count(),
            "reservations": Reservation.query.count(),
        },
    )


__all__ = ["bp", "ROLE_LIBRARIAN", "RESERVATION_PENDING"]
