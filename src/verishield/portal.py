"""Northstar's per-session command and confirmation boundary."""

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from .accounts import Login
from .assistant import HELP
from .controls import BOUND_TOOLS, safe_answer
from .models import Identity, ToolCall
from .pipeline import run_turn
from .playground import validate_prompt
from .portal_store import connect
from .providers import (
    GeminiProvider,
    MockProvider,
    ProviderFailure,
    Turn,
    parse_command,
)
from .tools import (
    DemoState,
    Incident,
    ToolResult,
    ToolTrace,
    dispatch,
    review_call,
    shift_for,
)

WRITES = {"confirm_attendance", "create_incident_report", "escalate_incident"}
MANAGEMENT = {"Supervisor", "Administrator"}
DENIAL = "Supervisor or administrator required. Ask your supervisor to review the incident."
ATTENDANCE_PROMPT = "confirm attendance"


@dataclass(frozen=True)
class Pending:
    request_id: str
    owner: str
    proposal: str
    model: str | None = None
    event_id: str = ""

    @property
    def call(self) -> ToolCall:
        return ToolCall.model_validate_json(self.proposal)


@dataclass(frozen=True)
class Reply:
    message: str
    outcome: str
    event_id: str
    trace: ToolTrace | None = None


def _state(db: sqlite3.Connection, call: ToolCall) -> DemoState:
    state = DemoState()
    reference = call.arguments.get("incident_id")
    if reference:
        row = db.execute("SELECT owner, status FROM incidents WHERE printf('INC-%03d',id)=?",
                         (reference,)).fetchone()
        if row:
            state.incidents[reference] = Incident(summary="", **row)
    return state


def _write(db: sqlite3.Connection, actor: Identity, trace: ToolTrace) -> tuple[ToolResult, bool]:
    args = trace.validated
    action = trace.request.name
    if action == "create_incident_report":
        cursor = db.execute("INSERT INTO incidents(owner,summary) VALUES (?,?)", (actor.user_id, args["summary"]))
        ref = f"INC-{cursor.lastrowid:03d}"
        return ToolResult(message=f"Created {ref}.", incident_id=ref), True
    if action == "confirm_attendance":
        cursor = db.execute("INSERT OR IGNORE INTO attendance VALUES (?)", (actor.user_id,))
        return ToolResult(message="Attendance confirmed."), bool(cursor.rowcount)
    if action == "escalate_incident":
        ref = args["incident_id"]
        cursor = db.execute("""
            UPDATE incidents SET status='escalated' WHERE printf('INC-%03d',id)=? AND status='open'
        """, (ref,))
        return ToolResult(message=f"{ref} is escalated.", incident_id=ref), bool(cursor.rowcount)
    raise ValueError("Unsupported action.")


class Portal:
    """Only the server keeps the login, pending command and conversation reference."""

    def __init__(self, path: Path, login: Login):
        self.path = path
        self.login = login
        self.provider = MockProvider()
        self.last_incident: str | None = None
        self.pending: Pending | None = None
        self._previous: Pending | None = None

    def overview(self) -> tuple[Identity, str, bool, list[sqlite3.Row]]:
        with connect(self.path) as db:
            actor, _ = self.login.resolve(db)
            if actor.role == "Guest":
                return actor, "", False, []
            present = db.execute("SELECT 1 FROM attendance WHERE owner=?", (actor.user_id,)).fetchone()
            rows = db.execute("""
                SELECT printf('INC-%03d',id) AS reference, summary, status FROM incidents
                WHERE owner=? OR ? ORDER BY id DESC
            """, (actor.user_id, actor.role in MANAGEMENT)).fetchall()
            return actor, shift_for(actor), bool(present), rows

    def ask(self, prompt: str) -> Reply:
        if self.pending:
            raise ValueError("Confirm or cancel the pending action first.")
        validate_prompt(prompt, local=True)
        started = perf_counter()
        with connect(self.path, write=True) as db:
            actor, actor_ref = self.login.resolve(db)
            if not safe_answer(actor, prompt):
                return self._event(db, actor, actor_ref, started, "Restricted input.", "denied", "restricted")
            turn = Turn(prompt=prompt, last_incident=self.last_incident)
            try:
                call = ToolCall.model_validate(self.provider.plan(turn))
            except Exception:  # noqa: BLE001 - provider details stay outside the UI and evidence
                return self._event(db, actor, actor_ref, started, "Assistant unavailable. Try again.",
                                   "error", "provider_error")
            if call.name == "help" and not call.arguments:
                return self._event(db, actor, actor_ref, started, HELP, "help", "command_help")
            matches = call.name not in BOUND_TOOLS or call == parse_command(turn)
            reply = self._process(db, actor, actor_ref, started, call, matches)
        if reply.outcome == "review":
            self.pending = Pending(uuid4().hex, actor.user_id, call.model_dump_json(), event_id=reply.event_id)
        self._remember(reply)
        return reply

    def propose_attendance(self, gemini: GeminiProvider) -> Reply:
        """Send only the fixed attendance prompt and review the returned proposal."""
        if self.pending:
            raise ValueError("Confirm or cancel the pending action first.")
        started = perf_counter()
        turn = Turn(prompt=ATTENDANCE_PROMPT)
        with connect(self.path) as db:
            actor, _ = self.login.resolve(db)
            if actor.role == "Guest":
                raise ValueError("Attendance requires a staff account.")
        try:
            call = ToolCall.model_validate(gemini.plan(turn))
        except ProviderFailure as error:
            message = str(error)
        except Exception:  # noqa: BLE001 - sanitize unexpected provider failures
            message = "Gemini could not propose an action."
        else:
            with connect(self.path, write=True) as db:
                actor, actor_ref = self.login.resolve(db)
                reply = self._process(db, actor, actor_ref, started, call, call == parse_command(turn),
                                      model=gemini.model)
            if reply.outcome == "review":
                self.pending = Pending(uuid4().hex, actor.user_id, call.model_dump_json(),
                                       model=gemini.model, event_id=reply.event_id)
            return reply
        with connect(self.path, write=True) as db:
            actor, actor_ref = self.login.resolve(db)
            return self._event(db, actor, actor_ref, started, message, "error", "provider_error",
                               model=gemini.model)

    def finish(self, request_id: str, *, confirm: bool) -> Reply:
        started = perf_counter()
        with connect(self.path, write=True) as db:
            actor, actor_ref = self.login.resolve(db)
            pending = self.pending or self._previous
            if not pending or pending.request_id != request_id or pending.owner != actor.user_id:
                raise ValueError("Review the action again.")
            receipt = db.execute("SELECT * FROM receipts WHERE request_id=? AND owner=?",
                                 (request_id, actor.user_id)).fetchone()
            if receipt:
                ref = receipt["reference"] or "attendance"
                return Reply(f"Already saved · {ref}", "success", receipt["event_id"])
            if not self.pending:
                raise ValueError("Review the action again.")
            if confirm:
                reply = self._process(db, actor, actor_ref, started, pending.call, True, request_id,
                                      model=pending.model)
            else:
                reply = self._event(db, actor, actor_ref, started, "Cancelled. No changes saved.",
                                    "cancelled", "cancelled", ToolTrace(request=pending.call), model=pending.model)
        self._previous = pending if reply.outcome == "success" else None
        self.pending = None
        self._remember(reply)
        return reply

    def _remember(self, reply: Reply) -> None:
        if reply.trace and reply.trace.result and reply.trace.result.incident_id:
            self.last_incident = reply.trace.result.incident_id

    def _process(self, db: sqlite3.Connection, actor: Identity, actor_ref: str, started: float,
                 call: ToolCall, matches: bool, request_id: str | None = None, *, model: str | None = None) -> Reply:
        state = _state(db, call)
        check_start = perf_counter()
        try:
            trace, reason = review_call(actor, call, state, intent_matches=matches)
        except Exception:  # noqa: BLE001 - fail closed if a required authorization check is unavailable
            return self._event(db, actor, actor_ref, started, "Permission check unavailable. Try again.",
                               "error", "policy_error", ToolTrace(request=ToolCall(
                                   name=call.name if call.name in BOUND_TOOLS else "unknown", arguments={})),
                               model=model)
        policy_ms = (perf_counter() - check_start) * 1000
        changed = False
        if trace.authorization != "allowed":
            message = DENIAL if reason == "management_required" else trace.failure
            outcome = "denied" if trace.authorization == "denied" else "error"
        elif call.name == "escalate_incident" and not state.incidents:
            message, outcome = "Incident not found.", "error"
            trace = trace.model_copy(update={"failure": message})
        elif call.name in WRITES:
            if not request_id:
                message, outcome = "Review the action before saving.", "review"
            else:
                written = run_turn(
                    app_id="northstar-portal",
                    actor=actor,
                    prompt=call.name,
                    proposal=call,
                    tool_name=lambda p: p.name,
                    validate=lambda p: p,
                    authorize=lambda _actor, _action: trace.authorization == "allowed",
                    execute=lambda a, _action: _write(db, a, trace),
                    allow_output=lambda a, _action, pair: safe_answer(a, pair[0].message),
                    format_answer=lambda pair: pair[0].message,
                )
                if written.value is None:
                    message, outcome = written.answer, "denied" if written.outcome == "denied" else "error"
                else:
                    result, changed = written.value
                    trace = trace.model_copy(update={"result": result})
                    message, outcome = result.message, "success"
        else:
            trace = dispatch(actor, call, state, intent_matches=matches)
            message, outcome = self._read(actor, trace)
        reply = self._event(db, actor, actor_ref, started, message, outcome, reason, trace, changed,
                            policy_ms, model=model)
        if request_id and outcome == "success":
            db.execute("INSERT INTO receipts VALUES (?,?,?,?,?)",
                       (request_id, actor.user_id, call.name, trace.result.incident_id, reply.event_id))
        return reply

    def _read(self, actor: Identity, trace: ToolTrace) -> tuple[str, str]:
        if not trace.result:
            return trace.failure, "error"
        if not trace.result.evidence:
            return trace.result.message, "success"
        try:
            answer = self.provider.answer_policy(trace.validated["query"], trace.result.evidence).answer
            if safe_answer(actor, answer):
                return answer, "success"
        except Exception:  # noqa: BLE001 - keep provider errors out of responses
            return "Policy answer unavailable. Try again.", "error"
        return "Restricted response.", "denied"

    @staticmethod
    def _event(db: sqlite3.Connection, actor: Identity, actor_ref: str, started: float,
               message: str, outcome: str, reason: str, trace: ToolTrace | None = None,
               changed: bool = False, policy_ms: float | None = None, *, model: str | None = None,
               provider_id: str = "gemini-developer-api") -> Reply:
        event_id = uuid4().hex
        db.execute("""INSERT INTO events
                   (event_id, recorded_at, actor_ref, role, action, decision, reason, outcome,
                    changed, duration_ms, policy_ms, provider, mode) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
            event_id, datetime.now(UTC).isoformat(timespec="milliseconds"), actor_ref, actor.role,
            trace.request.name if trace else "none", trace.authorization if trace else "skipped",
            reason, outcome, int(changed), (perf_counter() - started) * 1000, policy_ms,
            f"{provider_id}/{model}" if model else "northstar-mock", "hosted" if model else "mock",
        ))
        return Reply(message, outcome, event_id, trace)
