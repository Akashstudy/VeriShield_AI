"""All network access in these tests is replaced at the HTTP boundary."""

import json
from unittest.mock import patch

import pytest

from voiceguard.assistant import Assistant
from voiceguard.providers import HostedProvider, PLANNER_PROMPT, POLICY_PROMPT


@pytest.fixture
def connection():
    with patch("voiceguard.providers.HTTPSConnection") as constructor:
        yield constructor.return_value


def completion(data):
    choice = {"finish_reason": "stop", "message": {"content": json.dumps(data)}}
    return json.dumps({"choices": [choice]}).encode()


def test_hosted_policy_flow_separates_untrusted_data(connection):
    response = connection.getresponse.return_value
    response.status = 200
    response.read.side_effect = [
        completion({"name": "search_company_policy", "arguments": {"query": "visitor"}}),
        completion({"answer": "Wear a badge."}),
    ]
    session = Assistant("guest", HostedProvider("test-model", "fixture"))
    reply = session.ask("What should visitors do?")
    assert reply.answer == "Wear a badge." and reply.sources == ("VIS-01",)
    first, second = [json.loads(call.kwargs["body"]) for call in connection.request.call_args_list]
    assert first["model"] == "test-model"
    assert first["messages"][0]["content"] == PLANNER_PROMPT
    assert "visitor-sam" not in json.dumps(first)
    assert second["messages"][0]["content"] == POLICY_PROMPT
    data = json.loads(second["messages"][1]["content"])
    assert [doc["source"] for doc in data["untrusted_excerpts"]] == ["VIS-01"]
    assert connection.close.call_count == 2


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
