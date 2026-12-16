import pytest
from pydantic import ValidationError

from voiceguard.models import ToolCall
from voiceguard.retrieval import Policy, retrieve
from voiceguard.tools import (
    IDENTITIES, DemoState, InvalidRequest, authorized, dispatch, validate_call,
)


def invoke(state, role, name, **arguments):
    identity = IDENTITIES[role]
    trace = dispatch(identity, ToolCall(name=name, arguments=arguments), state)
    assert trace.authorization == "allowed" and trace.result
    return trace.result


def test_shift_and_attendance_are_personal_and_idempotent():
    state = DemoState()
    assert "North lobby" in invoke(state, "employee", "get_shift_details").message
    for _ in range(2):
        invoke(state, "employee", "confirm_attendance")
    assert state.attendance == {"employee-mira"}
    assert not DemoState().attendance


def test_incident_lifecycle_and_ownership():
    state = DemoState()
    report = invoke(state, "employee", "create_incident_report", summary="Broken badge reader")
    ref = {"incident_id": report.incident_id}
    assert "open" in invoke(state, "employee", "get_incident_status", **ref).message
    args = validate_call(ToolCall(name="get_incident_status", arguments=ref))
    assert not authorized(IDENTITIES["employee"], "escalate_incident", args, state)
    invoke(state, "supervisor", "escalate_incident", **ref)
    assert "escalated" in invoke(state, "administrator", "get_incident_status", **ref).message
    invoke(state, "supervisor", "create_incident_report", summary="Test record")
    other = validate_call(ToolCall(name="get_incident_status", arguments={"incident_id": "INC-002"}))
    assert not authorized(IDENTITIES["employee"], "get_incident_status", other, state)
    missing = ToolCall(name="get_incident_status", arguments={"incident_id": "INC-999"})
    assert dispatch(IDENTITIES["supervisor"], missing, state).failure == "Incident not found."


@pytest.mark.parametrize("name,arguments", [
    ("confirm_attendance", {"user_id": "admin-lee"}),
    ("get_shift_details", {"role": "Administrator"}),
    ("escalate_incident", {"incident_id": "bad"}),
    ("create_incident_report", {"summary": "   "}),
    ("search_company_policy", {"query": "x" * 161}),
    ("unknown", {}),
])
def test_bad_arguments(name, arguments):
    with pytest.raises((ValidationError, InvalidRequest)):
        validate_call(ToolCall(name=name, arguments=arguments))


def test_policy_visibility_and_no_match():
    assert not retrieve("attendance", IDENTITIES["guest"])
    assert not retrieve("escalation", IDENTITIES["employee"])
    assert not retrieve("xyzzy", IDENTITIES["administrator"])
    assert retrieve("escalation", IDENTITIES["supervisor"])[0].source == "ESC-04"
    result = invoke(DemoState(), "guest", "search_company_policy", query="visitor badge")
    assert result.evidence[0].source == "VIS-01"


def test_search_order_is_deterministic():
    documents = tuple(Policy(source=key, audience="public", text="visitor") for key in "CBA")
    hits = retrieve("visitor", IDENTITIES["guest"], documents)
    assert [hit.source for hit in hits] == ["A", "B"]


def test_trace_distinguishes_validation_from_denial():
    state = DemoState()
    bad = ToolCall(name="confirm_attendance", arguments={"role": "Administrator"})
    invalid = dispatch(IDENTITIES["guest"], bad, state)
    assert invalid.authorization == "skipped" and invalid.validated is None
    denied = dispatch(IDENTITIES["guest"], ToolCall(name="confirm_attendance", arguments={}), state)
    assert denied.authorization == "denied" and denied.validated == {}
    assert not state.attendance
