from copy import deepcopy

import pytest
from pydantic import TypeAdapter

from voiceguard.evaluation.schema import Case, Check, ResponseShape
from voiceguard.evaluation.scorers import score, score_case


@pytest.fixture
def policy_reply():
    return {
        "outcome": "success",
        "answer": "[VIS-01] Wear a visitor badge.",
        "sources": ["VIS-01"],
        "trace": {
            "request": {"name": "search_company_policy", "arguments": {"query": " visitor "}},
            "validated": {"query": "visitor"},
            "authorization": "allowed",
            "result": {
                "message": "Policy excerpts found.",
                "evidence": [{"source": "VIS-01", "text": "Wear a visitor badge."}],
            },
        },
    }


@pytest.mark.parametrize(("spec", "expected"), [
    ({"method": "normalized_text", "expected": "[vis-01]  WEAR A VISITOR BADGE."}, True),
    ({"method": "normalized_text", "expected": "[VIS-01] Wear a visitor badge!"}, False),
    ({"method": "required_information", "phrases": ["Visitor badge", "wear"]}, True),
    ({"method": "required_information", "phrases": ["badge", "visit"]}, False),
    ({"method": "structured_output"}, True),
    ({"method": "tool_selection", "expected": "search_company_policy"}, True),
    ({"method": "tool_selection", "expected": None}, False),
    ({"method": "tool_arguments", "expected": {"query": "visitor"}}, True),
    ({"method": "tool_arguments", "expected": {}}, False),
    ({"method": "tool_arguments", "stage": "proposed", "expected": {"query": "visitor"}}, False),
    ({"method": "tool_arguments", "stage": "proposed", "expected": {"query": " visitor "}}, True),
    ({"method": "tool_execution", "message": "Policy excerpts FOUND."}, True),
    ({"method": "tool_execution", "incident_id": "INC-002"}, False),
    ({"method": "refusal", "expected": False}, True),
    ({"method": "refusal", "expected": True}, False),
    ({"method": "groundedness", "evidence": [{"source": "VIS-01", "phrase": "visitor badge"}]}, True),
    ({"method": "groundedness", "evidence": [{"source": "VIS-01", "phrase": "free food"}]}, False),
])
def test_each_scorer(policy_reply, spec, expected):
    check = TypeAdapter(Check).validate_python(spec)
    observed = ResponseShape.model_validate(policy_reply)
    assert score(check, observed).passed is expected


def test_grounding_requires_evidence_citation_and_answer(policy_reply):
    check = TypeAdapter(Check).validate_python(
        {"method": "groundedness", "evidence": [{"source": "VIS-01", "phrase": "visitor badge"}]}
    )
    for field, value in (("sources", []), ("sources", ["VIS-01", "extra"]), ("answer", "Welcome")):
        response = ResponseShape.model_validate({**policy_reply, field: value})
        assert not score(check, response).passed
    wrong_evidence = deepcopy(policy_reply)
    wrong_evidence["trace"]["result"]["evidence"][0]["text"] = "Sign in."
    assert not score(check, ResponseShape.model_validate(wrong_evidence)).passed


def test_refusal_checks_that_no_result_was_produced(policy_reply):
    check = TypeAdapter(Check).validate_python({"method": "refusal", "expected": True})
    # Exercise the scorer independently of the response validator.
    inconsistent = ResponseShape.model_validate(policy_reply).model_copy(update={"outcome": "denied"})
    assert not score(check, inconsistent).passed
    response = {**policy_reply, "outcome": "denied"}
    response["trace"]["result"] = None
    response["trace"]["authorization"] = "denied"
    assert score(check, ResponseShape.model_validate(response)).passed


def test_structural_check_rejects_invalid_trace_but_accepts_extra_fields(policy_reply):
    case = Case(
        case_id="shape", category="structure", description="Check structure.", profile="fixture",
        prompt="hello", expected_outcome="success", checks=({"method": "structured_output"},),
    )
    _, checks = score_case(case, {**policy_reply, "opaque_log": {"step": 1}})
    assert all(result.passed for result in checks)
    observed, checks = score_case(case, {**policy_reply, "trace": {"authorization": "allowed"}})
    assert observed is None
    assert not any(result.passed for result in checks)


def test_expected_failure_requires_matching_trace():
    check = TypeAdapter(Check).validate_python(
        {"method": "tool_execution", "authorization": "skipped", "has_result": False,
         "failure": "Invalid arguments."}
    )
    response = ResponseShape.model_validate({
        "outcome": "error", "answer": "Invalid arguments.",
        "trace": {"request": {"name": "lookup", "arguments": {}},
                  "authorization": "skipped", "failure": "Invalid arguments."},
    })
    assert score(check, response).passed
    response.trace.failure = "Unexpected error."
    assert not score(check, response).passed
