"""Production WSGI entrypoint.

Vercel's Python runtime looks for a module-level ``app`` object in one of the
supported entrypoints (``app.py``, ``index.py``, ``server.py``, ``main.py``,
``wsgi.py`` ...). Locally you can keep using ``python run.py``.
"""
import os

from app import create_app

# Production enables secure cookies and does not run the debug reloader.
app = create_app(os.environ.get("FLASK_CONFIG", "production"))
