"""Shared Flask extension instances.

Keeping the extensions in a dedicated module avoids circular imports between
the application factory, the blueprints and the models.
"""
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

db = SQLAlchemy()
login_manager = LoginManager()
migrate = Migrate()
csrf = CSRFProtect()

login_manager.login_view = "auth.login"
login_manager.login_message = "برای دسترسی به این بخش باید وارد حساب کاربری خود شوید."
login_manager.login_message_category = "warning"
login_manager.session_protection = "strong"
