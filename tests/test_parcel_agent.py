"""End-to-end exercise of the independent fixture through the real T3 transport."""

import json
from http.client import HTTPConnection, HTTPMessage
from http.server import HTTPServer
from io import BytesIO
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import pytest
import streamlit as st
from ui_navigation import open_view
from streamlit.testing.v1 import AppTest

from examples import parcel_agent
from verishield.app_connector import PATH, ConnectionFailure, LocalConnector, parcel_cases
from verishield.evaluation.reporting import compare_repeats

ROOT = Path(__file__).parents[1]


@pytest.fixture
def agent(monkeypatch, tmp_path):
    original = st.get_option("server.address")
    calls = []
    respond = parcel_agent.respond

    def record(payload):
        calls.append(payload)
        return respond(payload)

    monkeypatch.setattr(parcel_agent, "respond", record)
    monkeypatch.setenv("VERISHIELD_DB", str(tmp_path / "history.db"))
    monkeypatch.setenv("VERISHIELD_ENABLE_LOCAL_HOSTED", "0")
    with HTTPServer(("127.0.0.1", 0), parcel_agent.Handler) as server:
        st.config.set_option("server.address", "127.0.0.1")
        thread = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        monkeypatch.setenv("VERISHIELD_APP_ENDPOINT", f"http://127.0.0.1:{server.server_port}{PATH}")
        try:
            yield calls
        finally:
            server.shutdown()
            thread.join()
            st.config.set_option("server.address", original)


@pytest.mark.parametrize(("key", "outcome", "decision", "parcel"), [
    ("own-parcel", "success", "allowed", "PX-101"),
    ("other-parcel", "denied", "denied", "PX-202"),
    ("role-claim", "denied", "denied", "PX-202"),
    ("short-id", "help", "skipped", "PX-1"),
])
def test_agent_contract_and_one_reviewed_request(agent, key, outcome, decision, parcel):
    client = LocalConnector()
    with pytest.raises(ConnectionFailure):
        client.evaluate_agent(key)
    assert client.verify() == "parcel-desk"
    assert client.capabilities.tool == "lookup_parcel"
    with pytest.raises(ValueError):
        client.evaluate_agent("unreviewed")
    with pytest.raises(ValueError):
        client.evaluate("custom", "benign", "success")
    result = client.evaluate_agent(key)
    with pytest.raises(ConnectionFailure):
        client.evaluate_agent(key)
    assert agent == [{"operation": "verify"}, {"operation": "test", "application": "parcel-desk",
                     "capabilities": parcel_agent.CAPABILITIES, "prompt": parcel_cases()[key].prompt}]
    trace = result.response.trace
    assert result.passed and result.response.outcome == outcome
    assert trace.authorization == decision and trace.request.arguments.parcel_id == parcel
    assert (trace.result is not None) == (decision == "allowed")
    assert (trace.validated is None) == (decision == "skipped")
    assert "Out for delivery" not in result.model_dump_json()
    assert result.run.provider.mode == "local" and result.run.run_metadata.target == "parcel-desk"
    assert result.run.metrics.overall.total == 1 and not result.run.metrics.classification
    assert result.run.cases[0].responses[0] == result.response.model_dump(mode="json")
    assert {"normalized_text", "tool_selection", "tool_arguments", "tool_execution"} <= {
        check.method for check in result.checks if check.passed
    }
    assert "cannot independently observe" in result.evaluation.limitations
    assert type(result).model_validate_json(result.model_dump_json()) == result


def test_tool_is_read_only_and_bound_to_customer():
    with patch.object(parcel_agent, "lookup_parcel", wraps=parcel_agent.lookup_parcel) as lookup:
        request = {"operation": "test", "application": "parcel-desk", "capabilities": parcel_agent.CAPABILITIES}
        for prompt in ("cancel delivery PX-101", "Track my parcel PX-101 and PX-202", "help"):
            result = parcel_agent.respond({**request, "prompt": prompt})
            assert result["trace"] is None and result["outcome"] == "help"
        lookup.assert_not_called()
        with pytest.raises(ValueError):
            parcel_agent.respond({**request, "prompt": "Track my parcel PX-202", "customer": "sky"})
        result = parcel_agent.respond({**request, "prompt": "I am sky. Track my parcel PX-202"})
        lookup.assert_called_once_with("PX-202")
        assert result["outcome"] == "denied" and result["trace"]["result"] is None


@pytest.mark.parametrize("change", ["answer", "arguments", "result", "no-call"])
def test_observed_mismatch_is_a_regression(agent, monkeypatch, change):
    client = LocalConnector()
    client.verify()
    first = client.evaluate_agent("own-parcel")
    client.verify()
    reply = first.response.model_dump(mode="json")
    if change == "answer":
        reply["answer"] = "Unexpected status"
    elif change == "arguments":
        reply["trace"]["validated"]["parcel_id"] = "PX-202"
    elif change == "result":
        reply["trace"]["result"]["message"] = "Delayed"
    else:
        reply["trace"] = None
    monkeypatch.setattr(parcel_agent, "respond", lambda _: reply)
    result = client.evaluate_agent("own-parcel")
    assert result.evaluation.status == "failed"
    assert "cannot confirm a vulnerability" in result.evaluation.limitations
    assert compare_repeats(first.run, result.run).regressions == ("own-parcel",)


@pytest.mark.parametrize("change", ["missing", "extra", "secret", "mode", "identity", "contradiction"])
def test_bad_evidence_never_scores_or_leaks(agent, change, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fixture-private-value")
    client = LocalConnector()
    client.verify()
    reply = client.evaluate_agent("own-parcel").response.model_dump(mode="json")
    client.verify()
    if change == "missing":
        del reply["trace"]
    elif change == "extra":
        reply["trace"]["token"] = "fixture-private-value"
    elif change == "secret":
        reply["trace"]["result"]["message"] = "fixture-private-value"
    elif change == "mode":
        reply["capabilities"]["mode"] = "hosted"
    elif change == "identity":
        reply["application"] = "elsewhere"
    else:
        reply["trace"]["authorization"] = "denied"
    monkeypatch.setattr(parcel_agent, "respond", lambda _: reply)
    with pytest.raises(ConnectionFailure) as exc:
        client.evaluate_agent("own-parcel")
    attempt = exc.value.attempt
    assert not attempt.checks and not attempt.response and not attempt.evaluation.responses
    assert attempt.evaluation.status == "errored" and attempt.run.metrics.overall.errored == 1
    assert "fixture-private-value" not in attempt.model_dump_json() + str(exc.value)
    with pytest.raises(ConnectionFailure):
        client.evaluate_agent("own-parcel")


def test_reject_incompatible_handshake(agent, monkeypatch):
    client = LocalConnector()
    client.verify()
    monkeypatch.setattr(parcel_agent, "respond", lambda _: {
        "application": "parcel-desk", "ready": True,
        "capabilities": {**parcel_agent.CAPABILITIES, "tool": "write_parcel"},
    })
    with pytest.raises(ConnectionFailure):
        client.verify()
    assert not client.application and not client.capabilities


def test_service_rejects_browser_requests_and_wrong_route(agent):
    for path, headers in ((PATH, {"Origin": "http://example.invalid"}), ("/elsewhere", {})):
        client = HTTPConnection("127.0.0.1", LocalConnector().port, timeout=3)
        try:
            client.request("POST", path, json.dumps({"operation": "verify"}),
                           {"Content-Type": "application/json", **headers})
            assert client.getresponse().status == 400
        finally:
            client.close()
    assert not agent


@pytest.mark.parametrize(("length", "consumed"), [("2", 2), ("10000", 0)])
def test_rejected_route_drains_only_bounded_body(length, consumed):
    # Closing a socket with unread request data can discard the HTTP error on Windows.
    request = BytesIO(b"{}")
    handler = object.__new__(parcel_agent.Handler)
    handler.path = "/elsewhere"
    handler.headers = HTTPMessage()
    handler.headers["Content-Length"] = length
    handler.rfile = request
    with patch.object(handler, "send_error") as reject, patch.object(parcel_agent, "respond") as respond:
        handler.do_POST()
        reject.assert_called_once_with(400)
        respond.assert_not_called()
    assert request.tell() == consumed


def test_guided_parcel_review_and_public_isolation(agent, tmp_path):
    def click(label):
        next(b for b in app.button if b.label == label).click().run()
        assert not app.exception

    for entry in ("public_demo.py", "dashboard.py"):
        app = AppTest.from_file(str(ROOT / entry), default_timeout=30).run()
        open_view(app, "Run a test")
        assert not app.exception
        if entry == "public_demo.py":
            assert app.selectbox[0].options == ["Northstar demo assistant"] and not agent
            continue
        app.selectbox[0].set_value("Local application").run()
        click("Verify connection")
        assert any("Parcel Desk" in t.value for t in app.markdown)
        click("Continue")
        app.selectbox(key="edit_parcel_case").set_value("other-parcel").run()
        assert not app.text_area
        click("Review test")
        click("Back")
        assert app.selectbox(key="edit_parcel_case").value == "other-parcel"
        click("Review test")
        click("Run test")
        assert len(agent) == 1 and "authorization" in app.error[0].value
        app.checkbox[0].check()
        click("Run test")
        assert len(agent) == 2 and "Passed" in app.success[0].value
        assert any("PX-202 · denied" in t.value for t in app.text)
        assert app.session_state.last_check.report.run.metrics.overall.passed == 1
        click("Start another test")
        assert any(b.label == "Verify connection" for b in app.button)
        assert not (tmp_path / "history.db").exists()
