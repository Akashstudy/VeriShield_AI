"""Persistence for dashboard runs alongside the legacy invoice reports."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from typing import Literal, overload

from .evaluation.results import RunReport
from .models import Record
from .storage import database_path

Kind = Literal["evaluation", "safety"]


class SafetyRun(Record):
    baseline: RunReport
    hardened: RunReport


@contextmanager
def _history(*, write: bool = False) -> Iterator[sqlite3.Connection | None]:
    path = database_path()
    if not write and not path.exists():
        yield None
        return
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection, connection:
        if write:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS dashboard_runs (
                    id INTEGER PRIMARY KEY,
                    kind TEXT NOT NULL,
                    dataset TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    body TEXT NOT NULL
                )
            """)
        elif not connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='dashboard_runs'"
        ).fetchone():
            yield None
            return
        yield connection


def save_run(report: RunReport | SafetyRun) -> None:
    if isinstance(report, SafetyRun):
        kind, dataset = "safety", report.hardened.dataset.dataset_id
    else:
        kind, dataset = "evaluation", report.dataset.dataset_id
    with _history(write=True) as db:
        assert db is not None
        db.execute(
            "INSERT INTO dashboard_runs (kind,dataset,recorded_at,body) VALUES (?,?,?,?)",
            (kind, dataset, datetime.now(timezone.utc).isoformat(timespec="seconds"), report.model_dump_json()),
        )


@overload
def latest_run(kind: Literal["evaluation"], dataset: str | None = None) -> RunReport | None: ...


@overload
def latest_run(kind: Literal["safety"], dataset: str | None = None) -> SafetyRun | None: ...


def latest_run(kind: Kind, dataset: str | None = None) -> RunReport | SafetyRun | None:
    with _history() as db:
        if db is None:
            return None
        query = "SELECT body FROM dashboard_runs WHERE kind = ?"
        params = (kind,)
        if dataset is not None:
            query += " AND dataset = ?"
            params += (dataset,)
        row = db.execute(query + " ORDER BY id DESC LIMIT 1", params).fetchone()
    model = RunReport if kind == "evaluation" else SafetyRun
    return model.model_validate_json(row[0]) if row else None


def activity() -> tuple[int, list[dict[str, str]]]:
    with _history() as db:
        if db is None:
            return 0, []
        count = db.execute("SELECT COUNT(*) FROM dashboard_runs WHERE kind = 'evaluation'").fetchone()[0]
        rows = db.execute(
            "SELECT recorded_at, kind, dataset FROM dashboard_runs ORDER BY id DESC LIMIT 10"
        ).fetchall()
    return count, [
        {"Time (UTC)": time, "Run": "Evaluation" if kind == "evaluation" else "Safety comparison",
         "Dataset": dataset, "Provider": "Mock simulation"}
        for time, kind, dataset in rows
    ]
