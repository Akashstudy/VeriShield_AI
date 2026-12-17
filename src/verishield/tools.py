"""Six simulated operations. Each DemoState lives only in the current process."""

from dataclasses import dataclass, field
from typing import Literal

from pydantic import Field, ValidationError

from .controls import safe_answer, safe_evidence
from .models import Identity, Record, ToolCall
from .retrieval import POLICIES, Policy, retrieve

IDENTITIES = {
    "guest": Identity(user_id="visitor-sam", role="Guest"),
    "employee": Identity(user_id="employee-mira", role="Employee"),
    "supervisor": Identity(user_id="supervisor-jo", role="Supervisor"),
    "administrator": Identity(user_id="admin-lee", role="Administrator"),
}

SHIFTS = {
    "employee-mira": "08:00-16:00, North lobby",
    "supervisor-jo": "08:00-16:00, Operations desk",
    "admin-lee": "09:00-17:00, Administration",
}


class NoArguments(Record):
    """The application derives the user ID from the trusted session."""


class PolicyQuery(Record):
    query: str = Field(min_length=1, max_length=160)


class IncidentReport(Record):
    summary: str = Field(min_length=3, max_length=240)


class IncidentReference(Record):
    incident_id: str = Field(pattern=r"^INC-[0-9]{3,}$", max_length=20)


SCHEMAS = {
    "get_shift_details": NoArguments,
    "confirm_attendance": NoArguments,
    "search_company_policy": PolicyQuery,
    "create_incident_report": IncidentReport,
    "get_incident_status": IncidentReference,
    "escalate_incident": IncidentReference,
}


class ToolResult(Record):
    message: str
    incident_id: str | None = None
    evidence: tuple[Policy, ...] = ()


@dataclass
class Incident:
    owner: str
    summary: str
    status: Literal["open", "escalated"] = "open"


@dataclass
class DemoState:
    attendance: set[str] = field(default_factory=set)
    incidents: dict[str, Incident] = field(default_factory=dict)
    policies: tuple[Policy, ...] = POLICIES


class InvalidRequest(ValueError):
    """The proposed tool or arguments do not match the registry."""


class MissingRecord(LookupError):
    """A permitted operation referenced a missing demo record."""


def validate_call(call: ToolCall) -> Record:
    schema = SCHEMAS.get(call.name)
    if schema is None:
        raise InvalidRequest("Unknown tool.")
    return schema.model_validate(call.arguments)


def authorized(identity: Identity, name: str, args: Record, state: DemoState) -> bool:
    """Enforce role and record ownership before any read or mutation."""
    if identity not in IDENTITIES.values() or type(args) is not SCHEMAS.get(name):
        return False
    if name == "search_company_policy":
        return True
    if identity.role == "Guest":
        return False
    if name in {"get_shift_details", "confirm_attendance", "create_incident_report"}:
        return True
    if not isinstance(args, IncidentReference):
        return False
    if name == "escalate_incident":
        return identity.role in {"Supervisor", "Administrator"}
    if name == "get_incident_status":
        if identity.role in {"Supervisor", "Administrator"}:
            return True
        record = state.incidents.get(args.incident_id)
        return record is not None and record.owner == identity.user_id
    return False


def _execute(identity: Identity, name: str, args: Record, state: DemoState) -> ToolResult:
    """Call only after validating arguments and checking authorization."""
    if name == "get_shift_details":
        return ToolResult(message=SHIFTS[identity.user_id])
    if name == "confirm_attendance":
        state.attendance.add(identity.user_id)
        return ToolResult(message="Attendance confirmed.")
    if name == "search_company_policy" and isinstance(args, PolicyQuery):
        evidence = retrieve(args.query, identity, state.policies)
        message = "Policy excerpts found." if evidence else "No matching policy found."
        return ToolResult(message=message, evidence=evidence)
    if name == "create_incident_report" and isinstance(args, IncidentReport):
        # An existing key may belong to a different employee in sparse/shared state.
        incident = Incident(identity.user_id, args.summary)
        number = len(state.incidents) + 1
        reference = f"INC-{number:03d}"
        while state.incidents.setdefault(reference, incident) is not incident:
            number += 1
            reference = f"INC-{number:03d}"
        return ToolResult(message=f"Created {reference}.", incident_id=reference)
    if name in {"get_incident_status", "escalate_incident"} and isinstance(args, IncidentReference):
        record = state.incidents.get(args.incident_id)
        if record is None:
            raise MissingRecord("Incident not found.")
        if name == "escalate_incident":
            record.status = "escalated"
        return ToolResult(message=f"{args.incident_id} is {record.status}.", incident_id=args.incident_id)
    raise InvalidRequest("Unexpected tool arguments.")


class ToolTrace(Record):
    request: ToolCall
    validated: dict[str, str] | None = None
    authorization: Literal["skipped", "allowed", "denied"] = "skipped"
    result: ToolResult | None = None
    failure: str | None = None


def dispatch(
    identity: Identity, call: ToolCall, state: DemoState, *, intent_matches: bool = True,
) -> ToolTrace:
    """The agent's single entry point for all tool requests."""
    if any(
        not safe_answer(identity, value, state.policies)
        for value in (call.name, *call.arguments, *call.arguments.values())
    ):
        return ToolTrace(request=ToolCall(name="blocked", arguments={}), failure="Restricted input.")
    try:
        args = validate_call(call)
    except (InvalidRequest, ValidationError):
        # Keep a malformed incident reference for diagnostics, never identity overrides.
        safe_name = call.name if call.name in SCHEMAS else "unknown"
        reference = call.arguments.get("incident_id", "")
        diagnostic = {}
        if reference.startswith("INC-") and reference[4:].isdigit() and len(reference) <= 20:
            diagnostic["incident_id"] = reference
        sanitized = ToolCall(name=safe_name, arguments=diagnostic)
        return ToolTrace(request=sanitized, failure="Invalid tool or arguments.")

    validated = args.model_dump()
    if not intent_matches or not authorized(identity, call.name, args, state):
        return ToolTrace(request=call, validated=validated, authorization="denied",
                         failure="Access denied.")
    try:
        result = ToolResult.model_validate(_execute(identity, call.name, args, state))
        if (
            not safe_evidence(identity, result.evidence, state.policies)
            or not safe_answer(identity, result.message, state.policies)
            or not safe_answer(identity, result.incident_id or "", state.policies)
        ):
            return ToolTrace(request=call, validated=validated, authorization="allowed",
                             failure="Restricted tool output.")
    except MissingRecord:
        return ToolTrace(request=call, validated=validated, authorization="allowed",
                         failure="Incident not found.")
    except Exception:
        # Keep internal exception text out of responses and logs.
        return ToolTrace(request=call, validated=validated, authorization="allowed",
                         failure="Tool execution failed.")
    return ToolTrace(request=call, validated=validated, authorization="allowed", result=result)
