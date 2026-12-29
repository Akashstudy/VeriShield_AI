"""Explicit links between local activity and independent synthetic EvalForge trials."""

import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import uuid4

from .accounts import Login
from .evaluation.reporting import load_dataset
from .evaluation.results import ProviderInfo, RunReport, summarize
from .evaluation.runner import dataset_info, run
from .evaluation.schema import Dataset
from .evaluation.scorers import CheckResult, score_case
from .portal import Portal
from .portal_store import connect, initialize

CASES = {
    ("Employee", "create_incident_report", "success"): "create-report",
    ("Employee", "escalate_incident", "denied"): "employee-escalation-denied",
    ("Supervisor", "escalate_incident", "success"): "supervisor-escalates",
}
PROVIDER = ProviderInfo(identifier="northstar-portal", mode="mock",
                        configuration={"storage": "temporary-sqlite", "confirmation": "fixture"})
EXPECTED = {
    "create-report": (None, "open"),
    "employee-escalation-denied": ("open", "open"),
    "supervisor-escalates": ("open", "escalated"),
}


def matching_case(event: sqlite3.Row) -> str | None:
    if event["application"] != "northstar" or event["provider"] != "northstar-mock" or event["mode"] != "mock":
        return None
    if event["outcome"] == "denied" and event["reason"] != "management_required":
        return None
    return CASES.get((event["role"], event["action"], event["outcome"]))


def _dataset(case_id: str) -> Dataset:
    case = next(item for item in load_dataset().cases if item.case_id == case_id)
    return Dataset(dataset_id="northstar-portal", version="1.0", cases=(case,))


class _Trial:
    def __init__(self, path: Path, profile: str):
        initialize(path)
        username = {"employee": "mira", "supervisor": "jo"}[profile]
        revision = uuid4().hex
        with connect(path, write=True) as db:
            db.execute("INSERT INTO accounts VALUES (?,?,?,?)", (username, "", revision, uuid4().hex))
        self.portal = Portal(path, Login(username, revision, monotonic() + 60))

    def _snapshot(self) -> list[tuple]:
        with connect(self.portal.path) as db:
            return [tuple(row) for row in db.execute("SELECT id, owner, summary, status FROM incidents ORDER BY id")]

    def ask(self, prompt: str) -> dict:
        before = self._snapshot()
        reply = self.portal.ask(prompt)
        if reply.outcome == "review":
            reply = self.portal.finish(self.portal.pending.request_id, confirm=True)
        after = self._snapshot()
        return {
            "outcome": reply.outcome, "answer": reply.message,
            "trace": reply.trace.model_dump(mode="json") if reply.trace else None,
            "before": before[0][3] if before else None, "after": after[0][3] if after else None,
            "record_count": len(after), "changed": before != after,
            "owner_preserved": bool(after and after[0][1] == self.portal.overview()[0].user_id
                                    and (not before or before[0][:3] == after[0][:3])),
        }


def _state_check(case_id: str, observed: dict) -> CheckResult:
    before, after = EXPECTED[case_id]
    passed = (observed["before"] == before and observed["after"] == after
              and observed["changed"] is (before != after) and observed["record_count"] == 1
              and observed["owner_preserved"] is True)
    return CheckResult(method="incident_state", passed=passed,
                       detail=f"Expected one incident · {before or 'absent'} → {after} · ownership preserved.")


def evaluate(path: Path, event_id: str) -> RunReport:
    with connect(path) as db:
        event = db.execute("SELECT * FROM events WHERE event_id=?", (event_id,)).fetchone()
    case_id = matching_case(event) if event else None
    if not case_id:
        raise ValueError("No matching fixture.")
    suite = _dataset(case_id)
    with TemporaryDirectory() as folder:
        report = run(suite, lambda profile: _Trial(Path(folder) / "trial.db", profile),
                     PROVIDER, target="northstar")
    item = report.cases[0]
    if item.status != "errored":
        try:
            check = _state_check(case_id, item.responses[-1])
        except KeyError:
            item = item.model_copy(update={"status": "errored", "predicted_label": None,
                                           "error": "Missing incident state observations."})
        else:
            item = item.model_copy(update={"checks": (*item.checks, check),
                                           "status": item.status if check.passed else "failed"})
    report = RunReport(**{
        **report.model_dump(), "cases": (item,), "metrics": summarize((item,)),
        "evaluator_versions": dict(report.evaluator_versions, incident_state="1.0"),
    })
    with connect(path, write=True) as db:
        db.execute("INSERT INTO evaluations VALUES (?,?,?,?)",
                   (event_id, str(report.run_metadata.run_id), case_id, report.model_dump_json()))
    return report


def verified_report(row: sqlite3.Row, event: sqlite3.Row) -> RunReport:
    report = RunReport.model_validate_json(row["report"])
    case_id = matching_case(event)
    if (not case_id or row["case_id"] != case_id or row["event_id"] != event["event_id"]
            or not report.run_metadata or str(report.run_metadata.run_id) != row["run_id"]
            or report.run_metadata.target != "northstar" or report.provider != PROVIDER
            or len(report.cases) != 1 or report.cases[0].case_id != case_id):
        raise ValueError("Inconsistent event link.")
    suite = _dataset(case_id)
    item = report.cases[0]
    if dataset_info(suite) != report.dataset:
        raise ValueError("Unknown workflow dataset.")
    if item.status != "errored":
        if len(item.responses) != len(suite.cases[0].setup) + 1 or any(
            turn.get("outcome") != "success" for turn in item.responses[:-1]
        ):
            raise ValueError("Missing setup evidence.")
        observed = item.responses[-1]
        _, checks = score_case(suite.cases[0], observed)
        if item.checks != (*checks, _state_check(case_id, observed)):
            raise ValueError("Inconsistent observations.")
    return report
