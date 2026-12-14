"""WSGI entry point for hosting the builder itself (e.g. `gunicorn wsgi:app` on Render)."""

from app import create_app

app = create_app()
