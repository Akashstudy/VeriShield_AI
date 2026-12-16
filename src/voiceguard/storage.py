"""Save complete reports with short-lived SQLite connections."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

from .models import Report


def database_path() -> Path:
    return Path(os.getenv("VOICEGUARD_DB", "var/voiceguard.sqlite3"))


def save_report(report: Report) -> None:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY, body TEXT NOT NULL)")
        db.execute("INSERT INTO reports (body) VALUES (?)", (report.model_dump_json(),))


def latest_report() -> Report | None:
    path = database_path()
    if not path.exists():
        return None
    with closing(sqlite3.connect(path)) as db:
        table = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reports'")
        if not table.fetchone():
            return None
        row = db.execute("SELECT body FROM reports ORDER BY id DESC LIMIT 1").fetchone()
    return Report.model_validate_json(row[0]) if row else None
