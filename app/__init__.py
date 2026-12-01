import os

import click
from flask import Flask, jsonify, request, send_from_directory
from sqlalchemy import event
from sqlalchemy.engine import Engine

from .config import Config
from .errors import register_error_handlers
from .extensions import db

PUBLIC_ENDPOINTS = {"auth.login", "health", "index", "sandbox", "static"}
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")


@event.listens_for(Engine, "connect")
def _sqlite_fk_on(dbapi_conn, _record):
    # SQLite ignores foreign keys unless asked; Postgres always enforces them.
    if dbapi_conn.__class__.__module__.startswith("sqlite3"):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")


def create_app(config=Config):
    app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static")
    app.config.from_object(config)
    app.json.sort_keys = False
    if not app.config.get("TESTING") and app.config["SECRET_KEY"].startswith("dev-only"):
        app.logger.warning("SECRET_KEY is the insecure dev default; set SECRET_KEY in production.")
    db.init_app(app)
    register_error_handlers(app)

    from . import auth
    from .api import audit, notes, roles, teams, users

    for bp in (auth.bp, users.bp, teams.bp, notes.bp, roles.bp, audit.bp):
        app.register_blueprint(bp)

    @app.before_request
    def _authenticate():
        if request.endpoint in PUBLIC_ENDPOINTS or request.method == "OPTIONS":
            return
        auth.authenticate_request()

    @app.get("/health")
    def health():
        db.session.execute(db.text("SELECT 1"))
        return jsonify(data={"status": "ok"})

    @app.get("/")
    def index():
        return send_from_directory(STATIC_DIR, "index.html")

    @app.get("/sandbox")
    def sandbox():
        """Host page for note previews. The CSP header sandboxes it even if opened directly."""
        resp = send_from_directory(STATIC_DIR, "sandbox.html")
        resp.headers["Content-Security-Policy"] = "sandbox allow-scripts"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.cli.command("init-db")
    @click.option("--demo", is_flag=True, help="Also load demo teams and users.")
    def init_db(demo):
        """Create tables, sync roles, ensure the admin account (ADMIN_EMAIL / ADMIN_PASSWORD)."""
        from .seed import demo_data, ensure_user, sync_roles

        db.create_all()
        sync_roles()
        ensure_user("Admin", os.environ.get("ADMIN_EMAIL", "admin@example.com"),
                    os.environ.get("ADMIN_PASSWORD", "admin12345"), "admin")
        if demo:
            demo_data()
        db.session.commit()
        click.echo("Database initialised.")

    return app
