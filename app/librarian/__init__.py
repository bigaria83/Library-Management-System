from flask import Blueprint

bp = Blueprint("librarian", __name__, url_prefix="/librarian")

from . import routes  # noqa: E402,F401
