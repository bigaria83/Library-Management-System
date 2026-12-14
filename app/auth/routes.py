"""Authentication: login, registration, logout."""
from __future__ import annotations

from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy import func, or_

from ..extensions import db
from ..forms import LoginForm, RegistrationForm, normalize_digits
from ..models import ROLE_MEMBER, User
from ..utils import dashboard_endpoint_for, generate_membership_number, safe_next_url
from . import bp


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for(dashboard_endpoint_for(current_user)))

    form = LoginForm()
    if form.validate_on_submit():
        identifier = normalize_digits(form.identifier.data.strip())
        user = User.query.filter(
            or_(
                func.lower(User.username) == identifier.lower(),
                func.lower(User.email) == identifier.lower(),
                User.membership_number == identifier,
                User.phone == identifier,
            )
        ).first()

        if user is None or not user.check_password(form.password.data):
            flash("نام کاربری یا رمز عبور اشتباه است.", "danger")
        elif not user.is_active:
            flash("حساب کاربری شما غیرفعال شده است. با کتابخانه تماس بگیرید.", "danger")
        else:
            login_user(user, remember=form.remember.data)
            flash(f"خوش آمدید {user.full_name}!", "success")
            target = request.args.get("next")
            if target and target.startswith("/") and not target.startswith("//"):
                return redirect(target)
            return redirect(url_for(dashboard_endpoint_for(user)))

    return render_template("auth/login.html", form=form)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for(dashboard_endpoint_for(current_user)))

    form = RegistrationForm()
    if form.validate_on_submit():
        user = User(
            first_name=form.first_name.data.strip(),
            last_name=form.last_name.data.strip(),
            username=form.username.data.strip(),
            email=form.email.data.strip().lower(),
            phone=normalize_digits(form.phone.data.strip()),
            role=ROLE_MEMBER,
            is_active=True,
            membership_number=generate_membership_number(),
        )
        user.set_password(form.password.data)
        try:
            db.session.add(user)
            db.session.commit()
        except Exception:
            db.session.rollback()
            # Extremely unlikely, but never leak a stack trace to the user.
            user.membership_number = generate_membership_number()
            db.session.add(user)
            db.session.commit()

        login_user(user)
        flash(
            f"حساب شما با شماره عضویت {user.membership_number} ساخته شد. خوش آمدید!",
            "success",
        )
        return redirect(url_for("member.home"))

    return render_template("auth/register.html", form=form)


@bp.route("/logout", methods=["GET", "POST"])
def logout():
    if current_user.is_authenticated:
        logout_user()
        flash("با موفقیت از حساب کاربری خارج شدید.", "info")
    return redirect(url_for("auth.login"))


__all__ = ["bp", "login", "register", "logout", "safe_next_url"]
