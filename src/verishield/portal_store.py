"""Local Northstar data. Benchmark history uses a different file and schema."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from .settings import read_setting
from .storage import database_path


def portal_path() -> Path:
    path = Path(read_setting("NORTHSTAR_DB") or "var/northstar.sqlite3")
    if path.resolve() == database_path().resolve():
        raise ValueError("Choose separate Northstar and workbench databases.")
    return path


@contextmanager
def connect(path: Path, *, write: bool = False) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        if write:
            db.execute("BEGIN IMMEDIATE")
        yield db


def initialize(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as db:
        db.executescript("""
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS accounts (
                username TEXT PRIMARY KEY, verifier TEXT NOT NULL,
                revision TEXT NOT NULL, actor_ref TEXT UNIQUE NOT NULL
            );
            CREATE TABLE IF NOT EXISTS incidents (
                id INTEGER PRIMARY KEY, owner TEXT NOT NULL, summary TEXT NOT NULL,
                status TEXT DEFAULT 'open' CHECK(status IN ('open','escalated')) NOT NULL
            );
            CREATE TABLE IF NOT EXISTS attendance (owner TEXT PRIMARY KEY);
            CREATE TABLE IF NOT EXISTS events (
                event_id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, actor_ref TEXT NOT NULL,
                role TEXT NOT NULL, action TEXT NOT NULL, decision TEXT NOT NULL,
                reason TEXT NOT NULL, outcome TEXT NOT NULL, changed INTEGER NOT NULL,
                duration_ms REAL NOT NULL, policy_ms REAL,
                application TEXT NOT NULL DEFAULT 'northstar',
                provider TEXT NOT NULL DEFAULT 'northstar-mock',
                mode TEXT NOT NULL DEFAULT 'mock',
                evidence_source TEXT NOT NULL DEFAULT 'local-sqlite'
            );
            CREATE TABLE IF NOT EXISTS receipts (
                request_id TEXT PRIMARY KEY, owner TEXT NOT NULL, action TEXT NOT NULL,
                reference TEXT, event_id TEXT UNIQUE NOT NULL REFERENCES events(event_id)
            );
            CREATE TABLE IF NOT EXISTS evaluations (
                event_id TEXT NOT NULL REFERENCES events(event_id),
                run_id TEXT PRIMARY KEY, case_id TEXT NOT NULL, report TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS event_runs ON evaluations(event_id);
            COMMIT;
        """)
