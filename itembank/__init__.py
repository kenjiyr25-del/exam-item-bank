"""Exam Item Bank and Randomized Test Generator (CS-10, ELEC4 Python)."""
from __future__ import annotations

import os

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from . import db

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(BASE_DIR, "data")
SAMPLE_CSV = os.path.join(BASE_DIR, "sample_data", "sample_questions.csv")


def data_dir() -> str:
    """Folder for the database and exports.

    On Railway, when a Volume is attached, Railway sets RAILWAY_VOLUME_MOUNT_PATH
    (for example /data). Using it means the database lives on the volume and
    survives redeploys even if DATABASE_PATH was not set.
    """
    return os.environ.get("RAILWAY_VOLUME_MOUNT_PATH") or DATA_DIR


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    # Render and Railway sit behind an HTTPS proxy. Trusting its X-Forwarded-* headers
    # makes full links (like the one in each paper's QR code) start with https://.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
    base = data_dir()
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or "dev-change-me",
        DATABASE=os.environ.get("DATABASE_PATH") or os.path.join(base, "itembank.db"),
        EXPORT_DIR=os.environ.get("EXPORT_DIR") or os.path.join(base, "exports"),
        # If APP_PASSWORD is set, every page asks for it first (keeps answer keys private).
        APP_PASSWORD=os.environ.get("APP_PASSWORD", ""),
        # Load the sample questions the first time the database is created.
        SEED_SAMPLE=os.environ.get("SEED_SAMPLE", "1") == "1",
        MAX_CONTENT_LENGTH=12 * 1024 * 1024,  # answer-sheet photos from phones
    )
    if config:
        app.config.update(config)

    os.makedirs(os.path.dirname(os.path.abspath(app.config["DATABASE"])), exist_ok=True)
    os.makedirs(app.config["EXPORT_DIR"], exist_ok=True)

    with app.app_context():
        conn = db.connect(app.config["DATABASE"])
        db.init_db(conn)
        if app.config["SEED_SAMPLE"]:
            seed_if_empty(conn)
        conn.close()

    app.teardown_appcontext(db.close_db)

    from .routes import bp
    app.register_blueprint(bp)

    @app.cli.command("seed")
    def seed_command():
        """Load the sample questions and TOS into the database."""
        conn = db.connect(app.config["DATABASE"])
        added = seed_sample(conn)
        conn.close()
        print(f"Added {added} sample questions.")

    return app


def seed_sample(conn) -> int:
    from .fileio import read_csv_file
    from .models import TableOfSpecifications, TOSRule

    questions, _errors = read_csv_file(SAMPLE_CSV)
    for q in questions:
        db.add_question(conn, q)
    if not conn.execute("SELECT 1 FROM tos LIMIT 1").fetchone():
        db.save_tos(conn, TableOfSpecifications(
            name="Python Midterm (sample)",
            rules=[
                TOSRule("Data Types", "easy", 2),
                TOSRule("Control Flow", "easy", 1),
                TOSRule("Control Flow", "medium", 1),
                TOSRule("Lists and Dictionaries", "medium", 2),
                TOSRule("Functions", "medium", 1),
                TOSRule("Classes and Objects", "hard", 1),
            ],
        ))
    return len(questions)


def seed_if_empty(conn) -> None:
    if conn.execute("SELECT 1 FROM questions LIMIT 1").fetchone():
        return
    if os.path.exists(SAMPLE_CSV):
        seed_sample(conn)
