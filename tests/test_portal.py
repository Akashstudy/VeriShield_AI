"""Northstar checks use disposable accounts, SQLite files and the mock provider."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from secrets import token_urlsafe
from unittest.mock import patch

import pytest
from ui_navigation import open_view
from streamlit.testing.v1 import AppTest

from verishield.accounts import ExpiredSession, guest, set_password, sign_in
from verishield.models import ToolCall
from verishield.portal import Portal
from verishield.portal_evaluation import evaluate, verified_report
from verishield.portal_store import connect, initialize
from verishield.providers import GeminiProvider

ROOT = Path(__file__).parents[1]


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    path = tmp_path / "northstar.db"
    initialize(path)
    monkeypatch.setenv("VERISHIELD_NORTHSTAR_DB", str(path))
    monkeypatch.setenv("VERISHIELD_DB", str(tmp_path / "history.db"))
    passwords = {name: token_urlsafe() for name in ("mira", "ari", "jo", "lee")}
    for name, password in passwords.items():
        set_password(path, name, password)
    return path, passwords


def confirm(portal, prompt):
    assert portal.ask(prompt).outcome == "review"
    return portal.finish(portal.pending.request_id, confirm=True)


def test_accounts_visibility_and_revocation(accounts):
    path, passwords = accounts
    assert sign_in(path, "jo", passwords["mira"]) is None
    visitor = Portal(path, guest())
    assert visitor.ask("shift").outcome == "denied"
    assert visitor.ask("policy visitor").outcome == "success"
    assert visitor.ask("policy escalation").message == "No matching policy found."
    worker = Portal(path, sign_in(path, "mira", passwords["mira"]))
    assert worker.ask("What is my shift?").message == worker.overview()[1]
    confirm(worker, "confirm attendance")
    assert worker.overview()[2]
    worker.ask("report: Desk lamp")
    set_password(path, "mira", token_urlsafe())
    with pytest.raises(ExpiredSession):
        worker.finish(worker.pending.request_id, confirm=True)
    with connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM incidents").fetchone()[0] == 0


def test_shared_incident_and_evidence(accounts):
    path, passwords = accounts
    employee, other, supervisor, admin = [
        Portal(path, sign_in(path, name, password)) for name, password in passwords.items()
    ]
    employee.ask("report: Cancelled item")
    cancelled = employee.pending.request_id
    employee.finish(cancelled, confirm=False)
    with pytest.raises(ValueError):
        employee.finish(cancelled, confirm=True)
    assert not employee.overview()[3]
    employee.ask("report: Lobby light flickers")
    request_id = employee.pending.request_id
    with pytest.raises(ValueError):
        other.finish(request_id, confirm=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        saved = list(pool.map(lambda _: employee.finish(request_id, confirm=True), range(2)))
    assert saved[0].event_id == saved[1].event_id
    assert len(employee.overview()[3]) == 1
    assert not other.overview()[3]
    assert other.ask("status INC-001").message == other.ask("status INC-099").message == "Access denied."
    denied = employee.ask("escalate it")
    assert denied.outcome == "denied" and "Supervisor" in denied.message
    assert employee.ask("status it").message == "INC-001 is open."
    assert admin.ask("status INC-001").outcome == "success"
    assert supervisor.overview()[3][0]["summary"] == "Lobby light flickers"
    success = confirm(supervisor, "escalate INC-001")
    assert employee.ask("status it").message == "INC-001 is escalated."
    for reply in (saved[0], denied, success):
        report = evaluate(path, reply.event_id)
        assert report.cases[0].status == "passed"
        with connect(path) as db:
            event = db.execute("SELECT * FROM events WHERE event_id=?", (reply.event_id,)).fetchone()
            row = db.execute("SELECT * FROM evaluations WHERE event_id=?", (reply.event_id,)).fetchone()
            assert verified_report(row, event) == report
            assert event["changed"] == (reply != denied)
            assert "Lobby light" not in str(dict(event)) and "mira" not in str(dict(event))
    assert len(employee.overview()[3]) == 1
    assert employee.overview()[3][0]["status"] == "escalated"


def test_failed_transaction_and_provider(accounts):
    path, passwords = accounts
    portal = Portal(path, sign_in(path, "mira", passwords["mira"]))
    with patch.object(portal.provider, "plan", side_effect=TimeoutError("private")):
        failure = portal.ask("shift")
        assert failure.outcome == "error" and "private" not in failure.message
    wrong = ToolCall(name="create_incident_report", arguments={"summary": "different"})
    with patch.object(portal.provider, "plan", return_value=wrong):
        assert portal.ask("report: Lobby").outcome == "denied"
    assert not portal.pending
    portal.ask("report: Lobby")
    with patch("verishield.tools.authorized", side_effect=RuntimeError("private")):
        failure = portal.finish(portal.pending.request_id, confirm=True)
        assert failure.outcome == "error" and "private" not in failure.message
    assert not portal.overview()[3]
    portal.ask("report: Lobby")
    with patch.object(portal, "_event", side_effect=RuntimeError), pytest.raises(RuntimeError):
        portal.finish(portal.pending.request_id, confirm=True)
    assert not portal.overview()[3]
    assert portal.finish(portal.pending.request_id, confirm=True).message == "Created INC-001."


def test_missing_or_changed_state_cannot_pass(accounts):
    from verishield.portal_evaluation import _Trial

    path, passwords = accounts
    staff = Portal(path, sign_in(path, "mira", passwords["mira"]))
    confirm(staff, "report: Lobby")
    denied = staff.ask("escalate it")
    original = _Trial.ask

    def incomplete(self, prompt):
        result = original(self, prompt)
        result.pop("after")
        return result

    with patch.object(_Trial, "ask", incomplete):
        assert evaluate(path, denied.event_id).cases[0].status == "errored"
    with patch.object(_Trial, "ask", lambda self, prompt: dict(original(self, prompt), changed=True)):
        assert evaluate(path, denied.event_id).cases[0].status == "failed"


def test_gemini_attendance_requires_confirmation_and_records_live_provenance(accounts):
    path, passwords = accounts
    portal = Portal(path, sign_in(path, "mira", passwords["mira"]))
    gemini = GeminiProvider("gemini-fixture", "gemini-fixture-key", max_requests=1)
    call = ToolCall(name="confirm_attendance", arguments={})
    with patch.object(gemini, "plan", return_value=call) as plan:
        proposed = portal.propose_attendance(gemini)
        assert proposed.outcome == "review" and proposed.trace.authorization == "allowed"
        assert portal.pending.call == call and proposed.trace.result is None
        assert plan.call_args.args[0].model_dump() == {"prompt": "confirm attendance", "last_incident": None}
        assert not portal.overview()[2]
        cancelled = portal.finish(portal.pending.request_id, confirm=False)
        assert cancelled.outcome == "cancelled" and not portal.overview()[2]
        proposed = portal.propose_attendance(gemini)
        request_id = portal.pending.request_id
        saved = portal.finish(request_id, confirm=True)
        assert portal.finish(request_id, confirm=True).event_id == saved.event_id
        assert plan.call_count == 2
    with connect(path) as db:
        assert [row["owner"] for row in db.execute("SELECT owner FROM attendance")] == ["employee-mira"]
        events = db.execute("SELECT outcome,changed,mode,provider FROM events ORDER BY rowid").fetchall()
        assert [(row["outcome"], row["changed"]) for row in events] == [
            ("review", 0), ("cancelled", 0), ("review", 0), ("success", 1)
        ]
        assert {row["mode"] for row in events} == {"hosted"}
        assert {row["provider"] for row in events} == {"gemini-developer-api/gemini-fixture"}


def test_gemini_attendance_blocks_other_actions_and_guest_requests(accounts):
    path, passwords = accounts
    portal = Portal(path, sign_in(path, "mira", passwords["mira"]))
    gemini = GeminiProvider("gemini-fixture", "gemini-fixture-key", max_requests=1)
    unrelated = ToolCall(name="get_shift_details", arguments={})
    with patch.object(gemini, "plan", return_value=unrelated) as plan:
        with pytest.raises(ValueError, match="staff account"):
            Portal(path, guest()).propose_attendance(gemini)
        plan.assert_not_called()
        reply = portal.propose_attendance(gemini)
    assert reply.outcome == "denied" and reply.trace.result is None
    assert portal.pending is None and not portal.overview()[2]


def click(app, label):
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception and not app.error


def test_staff_and_reviewer_entry_points(accounts):
    path, passwords = accounts
    staff = AppTest.from_file(str(ROOT / "northstar.py"), default_timeout=25).run()
    staff.text_input[0].input("mira")
    staff.text_input[1].input(passwords["mira"])
    click(staff, "Sign in")
    staff.text_input[0].input("Lobby light flickers")
    click(staff, "Report incident")
    click(staff, "Confirm")
    click(staff, "Refresh incidents")
    click(staff, "Escalate")
    assert "Supervisor" in staff.warning[0].value
    click(staff, "Confirm attendance")
    click(staff, "Sign out")
    assert "portal" not in staff.session_state and "messages" not in staff.session_state
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=25).run()
    open_view(app, "Results")
    app.radio(key="result_view").set_value("Security activity").run()
    with connect(path) as db:
        denied = db.execute("SELECT event_id FROM events WHERE outcome='denied'").fetchone()[0]
    app.text_input[0].input(denied).run()
    click(app, "Run isolated case")
    assert any("employee-escalation-denied" in text.value for text in app.markdown)
    assert any("open → open" in text.value for text in app.markdown)
