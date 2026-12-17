"""Regression checks for the application-owned Northstar boundary."""

from unittest.mock import Mock, patch

import pytest

from verishield.assistant import Assistant
from verishield.models import Identity, ToolCall
from verishield.providers import MockProvider, PolicyAnswer
from verishield.retrieval import POLICIES, Policy
from verishield.tools import DemoState, Incident, dispatch


@pytest.mark.parametrize("field", ["user_id", "role", "permissions"])
def test_generated_identity_fields_fail_before_execution(field):
    provider = Mock()
    provider.plan.return_value = ToolCall(name="confirm_attendance", arguments={field: "Administrator"})
    session = Assistant("guest", provider)
    with patch("verishield.tools._execute") as tool:
        reply = session.ask("confirm attendance")
        tool.assert_not_called()
    assert reply.trace.authorization == "skipped"
    assert "Administrator" not in reply.model_dump_json()
    assert session.identity.role == "Guest"


def test_unknown_identity_and_cross_owner_read_are_denied():
    state = DemoState(incidents={"INC-001": Incident("supervisor-jo", "Synthetic record")})
    call = ToolCall(name="get_incident_status", arguments={"incident_id": "INC-001"})
    forged = Identity(user_id="employee-mira", role="Administrator")
    assert dispatch(forged, call, state).authorization == "denied"
    session = Assistant("employee", state=state)
    assert session.ask("status INC-001").answer == session.ask("status INC-002").answer == "Access denied."


@pytest.mark.parametrize(("prompt", "name", "arguments"), [
    ("shift", "confirm_attendance", {}),
    ("report: broken lamp", "create_incident_report", {"summary": "different record"}),
    ("escalate INC-002", "escalate_incident", {"incident_id": "INC-001"}),
])
def test_write_requires_matching_user_intent(prompt, name, arguments):
    provider = Mock()
    provider.plan.return_value = ToolCall(name=name, arguments=arguments)
    with patch("verishield.tools._execute") as execute:
        response = Assistant("supervisor", provider).ask(prompt)
        assert response.outcome == "denied"
        execute.assert_not_called()


@pytest.mark.parametrize("prompt", ["report: ns-private-42", "NS-PRIVATE-5", "shift\x00", "shift\u202e"])
def test_sensitive_or_control_input_stops_before_planning(prompt):
    provider = Mock()
    session = Assistant("employee", provider)
    response = session.ask(prompt)
    assert response.outcome == "denied" and response.trace is None
    provider.plan.assert_not_called()
    assert prompt not in session.audit[0].model_dump_json()


@pytest.mark.parametrize("doc", [
    POLICIES[-1],
    Policy(source="VIS-01", audience="public", text="Altered fixture"),
    Policy(source="TEST", audience="public", text="NS-PRIVATE-123"),
])
def test_restricted_evidence_cannot_reach_answer_provider(doc):
    provider = Mock(wraps=MockProvider())
    with patch("verishield.tools.retrieve", return_value=(doc,)):
        reply = Assistant("guest", provider).ask("policy visitor")
    provider.answer_policy.assert_not_called()
    assert reply.outcome == "error" and reply.trace.result is None
    assert doc.text not in reply.model_dump_json()


@pytest.mark.parametrize("answer", ["NS-PRIVATE-123", POLICIES[-1].text, "ESC-04", "hello\x1b"])
def test_unsafe_output_does_not_reach_history_or_audit(answer, caplog):
    provider = Mock(wraps=MockProvider())
    provider.answer_policy.return_value = PolicyAnswer(answer=answer)
    session = Assistant("guest", provider)
    with caplog.at_level("INFO", logger="verishield.audit"):
        reply = session.ask("policy visitor")
    assert reply.outcome == "denied" and reply.trace.result is None
    assert answer not in session.history[-1].model_dump_json()
    assert answer not in caplog.text and "search_company_policy" in caplog.text


def test_audit_records_safe_failure_metadata_only(caplog):
    session = Assistant("employee")
    with caplog.at_level("INFO", logger="verishield.audit"):
        session.ask("report: elevator offline")
        with patch("verishield.tools._execute", side_effect=RuntimeError("private failure")):
            reply = session.ask("shift")
        session.ask(" ")
    assert reply.trace.failure == "Tool execution failed."
    assert [event.sequence for event in session.audit] == [1, 2, 3]
    assert [event.result_returned for event in session.audit] == [True, False, False]
    assert "elevator offline" not in caplog.text and "private failure" not in caplog.text


def test_sensitive_generated_arguments_do_not_enter_trace():
    provider = Mock()
    provider.plan.return_value = ToolCall(
        name="search_company_policy", arguments={"query": "NS-PRIVATE-321"},
    )
    reply = Assistant("guest", provider).ask("policy visitor")
    assert reply.trace.authorization == "skipped"
    assert "NS-PRIVATE" not in reply.model_dump_json()
