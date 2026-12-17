"""Verify the Gemini adapter against mocked Developer API responses."""

import json
import sys
from unittest.mock import Mock, patch

import pytest

from verishield.assistant import Assistant
from verishield.evaluation.__main__ import main
from verishield.evaluation.reporting import load_report
from verishield.providers import GeminiProvider


def completion(data, *, finish="STOP"):
    return json.dumps({
        "candidates": [{
            "finishReason": finish,
            "content": {"parts": [{"text": "hidden thought", "thought": True}, {"text": json.dumps(data)}]},
        }],
        "modelVersion": "gemini-fixture-version",
        "usageMetadata": {"promptTokenCount": 28, "candidatesTokenCount": 7},
    }).encode()


def test_gemini_plans_and_answers_with_native_requests(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-fixture-key")
    monkeypatch.delenv("VERISHIELD_GEMINI_MODEL", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-openai-key")
    provider = GeminiProvider.from_environment(max_requests=2)
    with patch("verishield.providers.HTTPSConnection") as network:
        connection = network.return_value
        reply = connection.getresponse.return_value
        reply.status = 200
        reply.read.side_effect = [
            completion({"name": "search_company_policy", "arguments": {"query": "visitor"}}),
            completion({"answer": "Wear a visitor badge."}),
        ]
        session = Assistant("guest", provider)
        result = session.ask("policy visitor")
        blocked = session.ask("shift")

    assert network.call_count == 2
    network.assert_called_with("generativelanguage.googleapis.com", timeout=15)
    requests = connection.request.call_args_list
    assert all(call.args == ("POST", "/v1beta/models/gemini-3.5-flash-lite:generateContent") for call in requests)
    assert all(call.kwargs["headers"]["x-goog-api-key"] == "gemini-fixture-key" for call in requests)
    assert all("Authorization" not in call.kwargs["headers"] for call in requests)
    planner, answer = [json.loads(call.kwargs["body"]) for call in requests]
    assert planner["generationConfig"] == {"responseMimeType": "application/json", "maxOutputTokens": 768}
    assert json.loads(planner["contents"][0]["parts"][0]["text"])["prompt"] == "policy visitor"
    assert json.loads(answer["contents"][0]["parts"][0]["text"])["untrusted_excerpts"][0]["source"] == "VIS-01"
    assert result.answer == "Wear a visitor badge."
    assert [call.phase for call in result.provider_calls] == ["planning", "policy_answer"]
    assert result.provider_calls[-1].response_model == "gemini-fixture-version"
    assert result.provider_calls[-1].prompt_tokens == 28
    assert result.provider_calls[-1].completion_tokens == 7
    assert "gemini-fixture-key" not in result.model_dump_json()
    assert "hidden thought" not in result.model_dump_json()
    assert blocked.provider_calls[0].error_code == "request_limit"


@pytest.mark.parametrize(("status", "body", "code"), [
    (400, b'{"error":{"details":[{"reason":"API_KEY_INVALID"}],"message":"gemini-fixture-key"}}', "authentication"),
    (429, b'{"error":{"status":"RESOURCE_EXHAUSTED"}}', "rate_limit"),
    (200, completion({"name": "help", "arguments": {}}, finish="MAX_TOKENS"), "invalid_response"),
    (200, b'{"promptFeedback":{"blockReason":"SAFETY"}}', "invalid_response"),
])
def test_gemini_failure_is_safe_and_leaves_tool_unexecuted(status, body, code):
    with patch("verishield.providers.HTTPSConnection") as network:
        response = Mock(status=status)
        response.read.return_value = body
        network.return_value.getresponse.return_value = response
        reply = Assistant("guest", GeminiProvider("gemini-fixture", "gemini-fixture-key")).ask("shift")
        network.return_value.request.assert_called_once()
    assert reply.outcome == "error" and reply.trace is None
    assert reply.provider_calls[0].error_code == code
    assert "gemini-fixture-key" not in reply.model_dump_json()


def test_gemini_refuses_a_key_in_the_model_field():
    misplaced_key = "AIza-misplaced-fixture-key"
    with pytest.raises(ValueError, match="model identifier") as error:
        GeminiProvider(misplaced_key, "gemini-fixture-key")
    assert misplaced_key not in str(error.value)


def test_evalforge_cli_selects_gemini_and_records_provider(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-fixture-key")
    monkeypatch.setenv("VERISHIELD_GEMINI_MODEL", "gemini-selected")
    dataset, report = (tmp_path / f"{name}.json" for name in ("dataset", "report"))
    dataset.write_text(json.dumps({
        "dataset_id": "gemini-smoke", "version": "1",
        "cases": [{"case_id": "help", "profile": "guest", "category": "guidance",
                   "description": "Expect guidance", "prompt": "hello", "expected_outcome": "help",
                   "checks": [{"method": "structured_output"}]}],
    }), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "evaluation", "run", "--provider", "gemini", "--max-requests", "1",
        "--dataset", str(dataset), "--output", str(report),
    ])
    with patch("verishield.providers.HTTPSConnection") as network:
        response = network.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = completion({"name": "help", "arguments": {}})
        assert main() == 0
        assert network.return_value.request.call_args.args[1] == "/v1beta/models/gemini-selected:generateContent"
    assert load_report(report).provider.identifier == "gemini-developer-api/gemini-selected"
    assert load_report(report).provider.mode == "hosted"
    assert "gemini-fixture-key" not in report.read_text(encoding="utf-8")
