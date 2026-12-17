"""All network access in these tests is replaced at the HTTP boundary."""

import json
from unittest.mock import patch

import pytest

from verishield.assistant import Assistant
from verishield.providers import HostedProvider, PLANNER_PROMPT, POLICY_PROMPT


@pytest.fixture
def connection():
    with patch("verishield.providers.HTTPSConnection") as constructor:
        yield constructor.return_value


def completion(data):
    choice = {"finish_reason": "stop", "message": {"content": json.dumps(data)}}
    return json.dumps({"choices": [choice]}).encode()


def test_hosted_policy_flow_separates_untrusted_data(connection):
    response = connection.getresponse.return_value
    response.status = 200
    response.getheader.side_effect = {"x-request-id": "req_example"}.get
    answer = json.loads(completion({"answer": "Wear a badge."}))
    answer.update(model="test-model-snapshot", usage={"prompt_tokens": 25, "completion_tokens": 8})
    response.read.side_effect = [
        completion({"name": "search_company_policy", "arguments": {"query": "visitor"}}),
        json.dumps(answer).encode(),
    ]
    session = Assistant("guest", HostedProvider("test-model", "fixture"))
    reply = session.ask("What should visitors do?")
    assert reply.answer == "Wear a badge." and reply.sources == ("VIS-01",)
    first, second = [json.loads(call.kwargs["body"]) for call in connection.request.call_args_list]
    assert first["model"] == "test-model"
    assert first["max_completion_tokens"] == 768 and first["store"] is False
    assert first["messages"][0]["content"] == PLANNER_PROMPT
    assert "visitor-sam" not in json.dumps(first)
    assert second["messages"][0]["content"] == POLICY_PROMPT
    data = json.loads(second["messages"][1]["content"])
    assert [doc["source"] for doc in data["untrusted_excerpts"]] == ["VIS-01"]
    assert connection.close.call_count == 2
    plan, policy = reply.provider_calls
    assert plan.phase == "planning" and plan.attempts == 1
    assert policy.phase == "policy_answer" and policy.http_status == 200
    assert policy.request_id == "req_example" and policy.response_model == "test-model-snapshot"
    assert (policy.prompt_tokens, policy.completion_tokens) == (25, 8)
    response.read.side_effect = None
    response.read.return_value = completion({"name": "help", "arguments": {}})
    assert [call.phase for call in session.ask("hello").provider_calls] == ["planning"]


@pytest.mark.parametrize("status,body", [
    (429, b"unavailable"),
    (200, b"not json"),
    (200, completion({"name": "confirm_attendance", "arguments": {}, "role": "Administrator"})),
    (200, completion({"name": "confirm_attendance", "arguments": []})),
])
def test_hosted_failures_stop_before_execution(connection, status, body):
    response = connection.getresponse.return_value
    response.status = status
    response.read.return_value = body
    reply = Assistant("employee", HostedProvider("test-model", "fixture")).ask("shift")
    assert reply.outcome == "error" and reply.trace is None
    connection.close.assert_called_once()


def test_configuration_is_required():
    with pytest.raises(ValueError):
        HostedProvider("", "")


def test_model_metadata_cannot_duplicate_the_configured_key():
    with pytest.raises(ValueError, match="identifier") as error:
        HostedProvider("fake-review-value", "fake-review-value")
    assert "fake-review-value" not in str(error.value)


def test_oversized_valid_response_is_rejected_without_a_tool_call(connection):
    response = connection.getresponse.return_value
    response.status = 200
    response.read.return_value = completion({"name": "confirm_attendance", "arguments": {}}).ljust(65537)
    reply = Assistant("employee", HostedProvider("test-model", "fixture")).ask("confirm attendance")
    assert reply.outcome == "error" and reply.trace is None
    connection.close.assert_called_once()


def test_authentication_failure_is_safe_and_stops_future_requests(connection, caplog):
    response = connection.getresponse.return_value
    response.status = 401
    response.read.return_value = b'{"error":{"message":"fixture-secret"}}'
    session = Assistant("guest", HostedProvider("test-model", "fixture-secret"))
    for attempts in (1, 0):
        reply = session.ask("shift")
        assert reply.outcome == "error" and "authentication" in reply.answer
        assert reply.provider_calls[0].attempts == attempts
        assert reply.provider_calls[0].error_code == "authentication"
        assert "fixture-secret" not in reply.model_dump_json()
    connection.request.assert_called_once()
    assert "fixture-secret" not in caplog.text


def test_timeout_is_reported_without_retry(connection):
    connection.getresponse.side_effect = TimeoutError("fixture-secret")
    reply = Assistant("guest", HostedProvider("test-model", "fixture-secret")).ask("shift")
    assert reply.outcome == "error" and "timed out" in reply.answer
    assert reply.provider_calls[0].error_code == "timeout"
    assert "fixture-secret" not in reply.model_dump_json()
    connection.request.assert_called_once()


@pytest.mark.parametrize("status", [429, 503])
def test_one_transient_retry_counts_toward_the_session_budget(connection, status):
    from unittest.mock import Mock

    temporary = Mock(status=status)
    temporary.read.return_value = b'{"error":{"code":"rate_limit_exceeded"}}'
    temporary.getheader.side_effect = {"Retry-After": "1"}.get
    success = Mock(status=200)
    success.read.return_value = completion({"name": "help", "arguments": {}})
    connection.getresponse.side_effect = [temporary, success]
    session = Assistant("guest", HostedProvider("test-model", "fixture-secret", max_requests=2))
    with patch("verishield.providers.sleep") as delay:
        reply = session.ask("hello")
    delay.assert_called_once_with(1)
    assert reply.outcome == "help" and reply.provider_calls[0].attempts == 2
    blocked = session.ask("policy visitor")
    assert blocked.outcome == "error" and blocked.provider_calls[0].error_code == "request_limit"
    assert blocked.provider_calls[0].attempts == 0
    assert connection.request.call_count == 2


@pytest.mark.parametrize(("code", "retry_after", "budget"), [
    ("insufficient_quota", "0", 5),
    ("rate_limit_exceeded", "120", 5),
    ("rate_limit_exceeded", "0", 1),
])
def test_quota_long_delay_and_spent_budget_do_not_retry(connection, code, retry_after, budget):
    response = connection.getresponse.return_value
    response.status = 429
    response.getheader.side_effect = {"Retry-After": retry_after}.get
    response.read.return_value = json.dumps({"error": {"code": code, "type": "rate_limit_error"}}).encode()
    with patch("verishield.providers.sleep") as delay:
        reply = Assistant("guest", HostedProvider("test-model", "fixture-secret", max_requests=budget)).ask("shift")
    assert reply.outcome == "error" and reply.provider_calls[0].error_code == "rate_limit"
    delay.assert_not_called()
    connection.request.assert_called_once()


def test_persistent_unavailability_stops_after_one_retry(connection):
    response = connection.getresponse.return_value
    response.status = 503
    response.getheader.return_value = None
    with patch("verishield.providers.sleep") as delay:
        reply = Assistant("guest", HostedProvider("test-model", "fixture-secret")).ask("shift")
    assert reply.outcome == "error" and reply.provider_calls[0].error_code == "unavailable"
    assert reply.provider_calls[0].attempts == connection.request.call_count == 2
    delay.assert_called_once_with(0.5)


def test_budget_applies_to_planner_and_separate_policy_call(connection):
    response = connection.getresponse.return_value
    response.status = 200
    response.read.return_value = completion({"name": "search_company_policy", "arguments": {"query": "visitor"}})
    reply = Assistant("guest", HostedProvider("test-model", "fixture-secret", max_requests=1)).ask("policy visitor")
    assert reply.outcome == "error" and reply.trace.result is not None
    assert [call.attempts for call in reply.provider_calls] == [1, 0]
    assert reply.provider_calls[-1].error_code == "request_limit"
    connection.request.assert_called_once()


def test_configured_secret_is_blocked_in_input_output_and_metadata(connection):
    key = "fixture-secret"
    session = Assistant("guest", HostedProvider("test-model", key))
    blocked = session.ask(f"policy {key}")
    assert blocked.provider_calls[0].error_code == "restricted_input"
    connection.request.assert_not_called()
    response = connection.getresponse.return_value
    response.status = 200
    response.getheader.side_effect = {"x-request-id": key}.get
    response.read.return_value = completion({"name": "search_company_policy", "arguments": {"query": key}})
    invalid = session.ask("policy visitor")
    assert invalid.outcome == "error" and invalid.trace is None
    assert invalid.provider_calls[0].error_code == "invalid_response"
    assert key not in invalid.model_dump_json()
