"""WTForms definitions (server-side validated)."""
from __future__ import annotations

import re

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    BooleanField,
    DateField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    NumberRange,
    Optional,
    Regexp,
    ValidationError,
)

from .models import Book, User


def _current_user_obj(form):
    return getattr(form, "user", None)


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
class LoginForm(FlaskForm):
    identifier = StringField(
        "نام کاربری، ایمیل یا شماره عضویت",
        validators=[DataRequired(message="نام کاربری یا شماره عضویت را وارد کنید.")],
        render_kw={"placeholder": "ایمیل یا شماره عضویت", "autocomplete": "username"},
    )
    password = PasswordField(
        "رمز عبور",
        validators=[DataRequired(message="رمز عبور را وارد کنید.")],
        render_kw={"placeholder": "رمز عبور", "autocomplete": "current-password"},
    )
    remember = BooleanField("مرا به خاطر بسپار")
    submit = SubmitField("ورود")


class RegistrationForm(FlaskForm):
    first_name = StringField(
        "نام",
        validators=[DataRequired(message="نام را وارد کنید."), Length(max=80)],
        render_kw={"placeholder": "نام"},
    )
    last_name = StringField(
        "نام خانوادگی",
        validators=[DataRequired(message="نام خانوادگی را وارد کنید."), Length(max=80)],
        render_kw={"placeholder": "نام خانوادگی"},
    )
    username = StringField(
        "نام کاربری",
        validators=[
            DataRequired(message="نام کاربری را وارد کنید."),
            Length(min=3, max=40, message="نام کاربری باید بین ۳ تا ۴۰ نویسه باشد."),
            Regexp(
                r"^[A-Za-z0-9_.]+$",
                message="نام کاربری فقط می‌تواند شامل حروف انگلیسی، عدد، نقطه و زیرخط باشد.",
            ),
        ],
        render_kw={"placeholder": "نام کاربری", "autocomplete": "username", "dir": "ltr"},
    )
    email = StringField(
        "ایمیل",
        validators=[
            DataRequired(message="ایمیل را وارد کنید."),
            Length(max=160),
            Email(message="ایمیل وارد‌شده معتبر نیست."),
        ],
        render_kw={"placeholder": "ایمیل", "autocomplete": "email", "dir": "ltr"},
    )
    phone = StringField(
        "شماره تلفن",
        validators=[
            DataRequired(message="شماره تلفن را وارد کنید."),
            Regexp(r"^0\d{10}$", message="شماره تلفن باید ۱۱ رقم و با ۰ شروع شود."),
        ],
        render_kw={"placeholder": "شماره تلفن", "dir": "ltr"},
    )
    password = PasswordField(
        "رمز عبور",
        validators=[
            DataRequired(message="رمز عبور را وارد کنید."),
            Length(min=8, message="رمز عبور باید حداقل ۸ نویسه باشد."),
        ],
        render_kw={"placeholder": "رمز عبور", "autocomplete": "new-password"},
    )
    confirm_password = PasswordField(
        "تکرار رمز عبور",
        validators=[
            DataRequired(message="تکرار رمز عبور را وارد کنید."),
            EqualTo("password", message="تکرار رمز عبور با رمز عبور یکسان نیست."),
        ],
        render_kw={"placeholder": "تکرار رمز عبور", "autocomplete": "new-password"},
    )
    submit = SubmitField("ثبت‌نام")

    def validate_username(self, field):
        if User.query.filter(User.username == field.data.strip()).first() is not None:
            raise ValidationError("این نام کاربری قبلاً ثبت شده است.")

    def validate_email(self, field):
        if User.query.filter(User.email == field.data.strip().lower()).first() is not None:
            raise ValidationError("این ایمیل قبلاً در سیستم ثبت شده است.")


# ---------------------------------------------------------------------------
# Books
# ---------------------------------------------------------------------------
class BookForm(FlaskForm):
    title = StringField(
        "عنوان کتاب",
        validators=[DataRequired(message="عنوان کتاب را وارد کنید."), Length(max=200)],
        render_kw={"placeholder": "عنوان کتاب"},
    )
    author = StringField(
        "نویسنده",
        validators=[DataRequired(message="نام نویسنده را وارد کنید."), Length(max=160)],
        render_kw={"placeholder": "نویسنده"},
    )
    isbn = StringField(
        "شابک (ISBN)",
        validators=[DataRequired(message="شابک را وارد کنید."), Length(max=32)],
        render_kw={"placeholder": "978-600-0000-00-0", "dir": "ltr"},
    )
    publisher = StringField(
        "ناشر", validators=[Optional(), Length(max=160)], render_kw={"placeholder": "ناشر"}
    )
    publication_year = IntegerField(
        "سال انتشار",
        validators=[
            Optional(),
            NumberRange(min=1300, max=2100, message="سال انتشار معتبر نیست."),
        ],
        render_kw={"placeholder": "سال انتشار", "dir": "ltr"},
    )
    category_id = SelectField("دسته‌بندی", coerce=int, validators=[Optional()])
    description = TextAreaField(
        "توضیحات",
        validators=[Optional(), Length(max=2000)],
        render_kw={"placeholder": "توضیحات کوتاه کتاب", "rows": 4},
    )
    total_copies = IntegerField(
        "تعداد کل نسخه‌ها",
        validators=[DataRequired(message="تعداد نسخه‌ها را وارد کنید.")],
        render_kw={"placeholder": "تعداد نسخه‌ها", "dir": "ltr"},
    )
    cover = FileField(
        "تصویر جلد",
        validators=[
            FileAllowed(
                ["png", "jpg", "jpeg", "gif", "webp"],
                "فرمت تصویر مجاز نیست (png، jpg، gif یا webp).",
            )
        ],
    )
    submit = SubmitField("ذخیره کتاب")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.book = None  # set by the view when editing

    def validate_isbn(self, field):
        value = field.data.strip()
        book = getattr(self, "book", None)
        existing = Book.query.filter(Book.isbn == value).first()
        if existing is not None and (book is None or existing.id != book.id):
            raise ValidationError("کتابی با این شابک قبلاً ثبت شده است.")

    def validate_total_copies(self, field):
        if field.data is None or field.data < 0:
            raise ValidationError("تعداد نسخه‌ها باید صفر یا بیشتر باشد.")
        if field.data > 10000:
            raise ValidationError("تعداد نسخه‌ها بیش از حد مجاز است.")
        book = getattr(self, "book", None)
        if book is not None:
            active_loans = book.active_loan_count
            if field.data < active_loans:
                raise ValidationError(
                    f"تعداد نسخه‌ها نمی‌تواند کمتر از امانت‌های فعال ({active_loans}) باشد."
                )


class CategoryForm(FlaskForm):
    name = StringField(
        "نام دسته‌بندی",
        validators=[DataRequired(message="نام دسته‌بندی را وارد کنید."), Length(max=120)],
        render_kw={"placeholder": "نام دسته‌بندی"},
    )
    description = TextAreaField(
        "توضیحات", validators=[Optional(), Length(max=500)], render_kw={"rows": 3}
    )
    submit = SubmitField("افزودن دسته‌بندی")

    def validate_name(self, field):
        from .models import Category

        if Category.query.filter(Category.name == field.data.strip()).first() is not None:
            raise ValidationError("این دسته‌بندی قبلاً ثبت شده است.")


# ---------------------------------------------------------------------------
# Circulation
# ---------------------------------------------------------------------------
class LoanForm(FlaskForm):
    member = StringField(
        "شماره عضویت یا نام کاربری عضو",
        validators=[DataRequired(message="شماره عضویت یا نام کاربری عضو را وارد کنید.")],
        render_kw={"placeholder": "شماره عضویت", "dir": "ltr", "list": "members-list"},
    )
    book = StringField(
        "شابک یا عنوان کتاب",
        validators=[DataRequired(message="شابک یا عنوان کتاب را وارد کنید.")],
        render_kw={"placeholder": "شناسه / عنوان کتاب", "list": "books-list"},
    )
    due_date = DateField(
        "تاریخ سررسید",
        validators=[Optional()],
        render_kw={"type": "date"},
    )
    submit = SubmitField("ثبت امانت")


class ReturnForm(FlaskForm):
    loan_id = IntegerField(
        "شناسه امانت",
        validators=[DataRequired(message="شناسه امانت را وارد کنید.")],
        render_kw={"placeholder": "شناسه امانت", "dir": "ltr"},
    )
    return_date = DateField(
        "تاریخ بازگشت", validators=[Optional()], render_kw={"type": "date"}
    )
    submit = SubmitField("بررسی و ثبت بازگشت")


# ---------------------------------------------------------------------------
# Users (admin / librarian)
# ---------------------------------------------------------------------------
class UserForm(FlaskForm):
    first_name = StringField(
        "نام",
        validators=[DataRequired(message="نام را وارد کنید."), Length(max=80)],
        render_kw={"placeholder": "نام"},
    )
    last_name = StringField(
        "نام خانوادگی",
        validators=[DataRequired(message="نام خانوادگی را وارد کنید."), Length(max=80)],
        render_kw={"placeholder": "نام خانوادگی"},
    )
    username = StringField(
        "نام کاربری",
        validators=[
            DataRequired(message="نام کاربری را وارد کنید."),
            Length(min=3, max=40),
            Regexp(r"^[A-Za-z0-9_.]+$", message="نام کاربری معتبر نیست."),
        ],
        render_kw={"placeholder": "نام کاربری", "dir": "ltr"},
    )
    email = StringField(
        "ایمیل",
        validators=[DataRequired(), Length(max=160), Email(message="ایمیل معتبر نیست.")],
        render_kw={"placeholder": "ایمیل", "dir": "ltr"},
    )
    phone = StringField(
        "شماره تلفن",
        validators=[Optional(), Regexp(r"^0\d{10}$", message="شماره تلفن معتبر نیست.")],
        render_kw={"placeholder": "شماره تلفن", "dir": "ltr"},
    )
    role = SelectField(
        "نقش",
        choices=[
            ("member", "عضو"),
            ("librarian", "کتابدار"),
            ("admin", "مدیر سیستم"),
        ],
        validators=[DataRequired()],
    )
    password = PasswordField(
        "رمز عبور",
        render_kw={"placeholder": "برای عدم تغییر خالی بگذارید", "autocomplete": "new-password"},
    )
    is_active = BooleanField("حساب فعال است", default=True)
    submit = SubmitField("ذخیره")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = None
        self.require_password = False

    def validate_username(self, field):
        value = field.data.strip()
        existing = User.query.filter(User.username == value).first()
        current = _current_user_obj(self)
        if existing is not None and (current is None or existing.id != current.id):
            raise ValidationError("این نام کاربری قبلاً ثبت شده است.")

    def validate_email(self, field):
        value = field.data.strip().lower()
        existing = User.query.filter(User.email == value).first()
        current = _current_user_obj(self)
        if existing is not None and (current is None or existing.id != current.id):
            raise ValidationError("این ایمیل قبلاً ثبت شده است.")

    def validate_password(self, field):
        if not field.data:
            if self.require_password:
                raise ValidationError("رمز عبور را وارد کنید.")
            return
        if len(field.data) < 8:
            raise ValidationError("رمز عبور باید حداقل ۸ نویسه باشد.")


class MemberForm(FlaskForm):
    """Librarian-facing edit form for member contact details."""

    first_name = StringField("نام", validators=[DataRequired(), Length(max=80)])
    last_name = StringField("نام خانوادگی", validators=[DataRequired(), Length(max=80)])
    email = StringField(
        "ایمیل",
        validators=[DataRequired(), Length(max=160), Email(message="ایمیل معتبر نیست.")],
        render_kw={"dir": "ltr"},
    )
    phone = StringField(
        "شماره تلفن",
        validators=[Optional(), Regexp(r"^0\d{10}$", message="شماره تلفن معتبر نیست.")],
        render_kw={"dir": "ltr"},
    )
    is_active = BooleanField("حساب فعال است", default=True)
    submit = SubmitField("ذخیره تغییرات")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = None

    def validate_email(self, field):
        value = field.data.strip().lower()
        existing = User.query.filter(User.email == value).first()
        current = _current_user_obj(self)
        if existing is not None and (current is None or existing.id != current.id):
            raise ValidationError("این ایمیل متعلق به کاربر دیگری است.")


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
class SettingsForm(FlaskForm):
    library_name = StringField("نام کتابخانه", validators=[DataRequired(), Length(max=120)])
    library_subtitle = StringField("زیرعنوان", validators=[Optional(), Length(max=160)])
    library_email = StringField(
        "ایمیل کتابخانه", validators=[Optional(), Email(message="ایمیل معتبر نیست.")]
    )
    library_phone = StringField("تلفن کتابخانه", validators=[Optional(), Length(max=30)])
    library_address = StringField("نشانی", validators=[Optional(), Length(max=255)])
    borrow_days = IntegerField(
        "مدت امانت (روز)",
        validators=[DataRequired(), NumberRange(min=1, max=120)],
        render_kw={"dir": "ltr"},
    )
    max_active_loans = IntegerField(
        "حداکثر امانت فعال هر عضو",
        validators=[DataRequired(), NumberRange(min=1, max=50)],
        render_kw={"dir": "ltr"},
    )
    daily_fine = IntegerField(
        "جریمه روزانه (تومان)",
        validators=[DataRequired(), NumberRange(min=0, max=10_000_000)],
        render_kw={"dir": "ltr"},
    )
    submit = SubmitField("ذخیره تنظیمات")


class ConfirmForm(FlaskForm):
    """Empty form used for CSRF-protected action buttons (delete, pay, …)."""

    submit = SubmitField("تأیید")


def normalize_digits(value: str) -> str:
    """Convert Persian/Arabic digits to ASCII digits."""
    translation = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    return (value or "").translate(translation)


phone_re = re.compile(r"^0\d{10}$")
