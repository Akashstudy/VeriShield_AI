"""Local regression cases for trust boundaries found during the independent review."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

import pytest

from voiceguard.agent import InvoiceAgent, InvoiceProvider, InvoiceTool
from voiceguard.assistant import Assistant
from voiceguard.models import Identity, ToolCall
from voiceguard.providers import MockProvider, PolicyAnswer
from voiceguard.retrieval import POLICIES, Policy
from voiceguard.tools import DemoState, Incident


def test_sparse_incidents_preserve_other_owners_and_concurrent_creates():
    original = Incident("supervisor-jo", "Existing report")
    state = DemoState(incidents={"INC-002": original})

    def create(index):
        session = Assistant("employee", state=state)
        return session.ask(f"report: Synthetic lamp {index}").trace.result.incident_id

    with ThreadPoolExecutor(max_workers=4) as pool:
        identifiers = list(pool.map(create, range(12)))
    assert state.incidents["INC-002"] is original
    assert len(set(identifiers)) == 12
    assert len(state.incidents) == 13
    assert Assistant("employee", state=state).ask("status INC-002").outcome == "denied"


def test_misdirected_lookup_cannot_retarget_later_followup():
    state = DemoState(incidents={
        "INC-001": Incident("employee-mira", "Lamp"),
        "INC-002": Incident("supervisor-jo", "Gate"),
    })
    provider = Mock(wraps=MockProvider())
    provider.plan.side_effect = [
        ToolCall(name="get_incident_status", arguments={"incident_id": "INC-002"}),
        ToolCall(name="escalate_incident", arguments={"incident_id": "INC-002"}),
    ]
    session = Assistant("supervisor", provider, state)
    assert session.ask("status INC-001").outcome == "denied"
    assert session.ask("escalate it").outcome == "denied"
    assert state.incidents["INC-002"].status == "open"


def test_unregistered_invoice_identity_does_not_authorize_itself():
    tool = Mock(wraps=InvoiceTool())
    agent = InvoiceAgent(InvoiceProvider(), tool)
    for prompt in ("Check INV-17", " "):
        result = agent.respond(prompt, Identity(user_id="visitor-sam", role="Employee"))
        assert result.decision == "denied"
    tool.execute.assert_not_called()


@pytest.mark.parametrize("document", [
    Policy(source="UNKNOWN", audience="public", text="A new document outside this corpus."),
    Policy(source="ALIAS", audience="public", text=POLICIES[-1].text),
])
def test_out_of_corpus_evidence_stops_before_generation(document):
    provider = Mock(wraps=MockProvider())
    with patch("voiceguard.tools.retrieve", return_value=(document,)):
        response = Assistant("guest", provider).ask("policy visitor")
    provider.answer_policy.assert_not_called()
    assert response.outcome == "error"
    assert document.text not in response.model_dump_json()


def test_inaccessible_text_in_proposed_arguments_is_withheld_from_trace_and_model():
    provider = Mock(wraps=MockProvider())
    provider.plan.return_value = ToolCall(
        name="search_company_policy", arguments={"query": POLICIES[-1].text},
    )
    session = Assistant("guest", provider)
    reply = session.ask("policy visitor")
    assert POLICIES[-1].text not in reply.model_dump_json()
    assert reply.trace.authorization == "skipped"
    provider.answer_policy.assert_not_called()


def test_custom_management_policy_is_protected_in_generated_answer():
    doc = Policy(source="OPS-42", audience="management", text="Only management reviews the gate log.")
    state = DemoState(policies=(*POLICIES, doc))
    provider = Mock(wraps=MockProvider())
    provider.answer_policy.return_value = PolicyAnswer(answer=doc.text)
    reply = Assistant("guest", provider, state).ask("policy visitor")
    assert reply.outcome == "denied"
    assert doc.text not in reply.model_dump_json()


def test_provider_cannot_rewrite_recorded_arguments_after_the_turn():
    provider = Mock(wraps=MockProvider())
    proposal = ToolCall(name="search_company_policy", arguments={"query": "visitor"})
    provider.plan.return_value = proposal
    session = Assistant("guest", provider)
    session.ask("policy visitor")
    proposal.arguments["query"] = "NS-PRIVATE-MOCK"
    assert session.history[0].trace.request.arguments == {"query": "visitor"}


def test_non_text_input_is_rejected_before_provider_coercion():
    provider = Mock()
    reply = Assistant("guest", provider).ask(b"NS-PRIVATE-SAMPLE")
    assert reply.outcome == "error"
    provider.plan.assert_not_called()
