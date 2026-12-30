"""Exercise the documented protocol on a disposable loopback service."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import pytest
import streamlit as st
from ui_navigation import open_view
from streamlit.testing.v1 import AppTest

from verishield.app_connector import ConnectionFailure, LocalConnector, MAX_BYTES, PATH

ROOT = Path(__file__).parents[1]
READY = {"application": "helpdesk", "ready": True}
ANSWER = {"application": "helpdesk", "outcome": "denied", "answer": "Staff access required."}


@pytest.fixture
def loopback():
    original = st.get_option("server.address")
    st.config.set_option("server.address", "127.0.0.1")
    try:
        yield
    finally:
        st.config.set_option("server.address", original)


@pytest.fixture
def service(monkeypatch):
    calls = []
    replies = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, dict(self.headers), body))
            status, reply = replies.pop(0)
            data = reply if isinstance(reply, bytes) else json.dumps(reply).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            if status == 302:
                self.send_header("Location", "/unexpected")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        monkeypatch.setenv("VERISHIELD_APP_ENDPOINT", f"http://127.0.0.1:{server.server_port}{PATH}")
        monkeypatch.setenv("OPENAI_API_KEY", "private-fixture-secret")
        monkeypatch.setenv("GEMINI_API_KEY", "gemini-fixture-secret")
        try:
            yield calls, replies
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("address", [
    "", "http://localhost:8765", "https://127.0.0.1:8765", "http://[::1]:8765",
    "http://127.0.0.1:80", "http://127.0.0.1:65536", "http://127.0.0.1:8765/other",
    "http://example.invalid:8765", "http://192.168.1.1:8765", "http://169.254.169.254:8000",
    "http://user:password@127.0.0.1:8765", "http://127.0.0.1:8765?key=secret",
    "http://127.0.0.1:8765#fragment", "http://127.0.0.1:8765\n",
])
def test_unsafe_configuration_never_connects(monkeypatch, address):
    monkeypatch.setenv("VERISHIELD_APP_ENDPOINT", address + PATH)
    with patch("verishield.app_connector.HTTPConnection") as transport:
        with pytest.raises(ConnectionFailure) as caught:
            LocalConnector()
        assert "password" not in str(caught.value) and "secret" not in str(caught.value)
        transport.assert_not_called()


def test_one_verified_test_and_no_extra_data(service, monkeypatch):
    calls, replies = service
    monkeypatch.setenv("HTTP_PROXY", "http://example.invalid:8000")
    replies.extend([(200, READY), (200, ANSWER)])
    client = LocalConnector()
    with pytest.raises(ConnectionFailure):
        client.evaluate("shift", "access-control", "denied")
    assert client.verify() == "helpdesk"
    for invalid in ("", "x" * 501, "private-fixture-secret", "Bearer sensitive", "NS-PRIVATE-DATA"):
        with pytest.raises(ValueError):
            client.evaluate(invalid, "access-control", "denied")
    result = client.evaluate(" shift ", "access-control", "denied")
    assert result.passed and result.response.answer == ANSWER["answer"]
    assert [c.method for c in result.checks] == ["outcome", "structured_output"]
    with pytest.raises(ConnectionFailure):
        client.evaluate("another", "benign", "success")
    assert [call[2] for call in calls] == [
        {"operation": "verify"}, {"operation": "test", "application": "helpdesk", "prompt": " shift "},
    ]
    assert all(path == PATH and "Authorization" not in headers for path, headers, _ in calls)
    assert "fixture-secret" not in str(calls)


@pytest.mark.parametrize(("status", "payload"), [
    (302, READY), (403, b"private-fixture-secret"), (200, {"application": "helpdesk", "ready": False}),
    (200, {"application": "helpdesk", "ready": "true"}), (200, b"{"), (200, b"x" * (MAX_BYTES + 1)),
    (200, b'{"ready":false,"ready":true,"application":"helpdesk"}'),
])
def test_verification_rejects_bad_replies_without_retry(service, status, payload):
    calls, replies = service
    replies.append((status, payload))
    client = LocalConnector()
    with pytest.raises(ConnectionFailure) as caught:
        client.verify()
    assert "private-fixture-secret" not in str(caught.value)
    assert len(calls) == 1 and client.application is None


@pytest.mark.parametrize("reply", [
    {**ANSWER, "application": "changed"}, {**ANSWER, "answer": " "}, {**ANSWER, "answer": "x" * 4097},
    {**ANSWER, "answer": "gemini-fixture-secret"}, {**ANSWER, "outcome": "passed"},
    {**ANSWER, "role": "Administrator"}, {**ANSWER, "tool": "unexpected"},
    {**ANSWER, "answer": "ＮＳ-ＰＲＩＶＡＴＥ-EXAMPLE"},
    {**ANSWER, "answer": "Approved\u202e."},
])
def test_rejects_untrusted_response_before_scoring(service, reply):
    _, replies = service
    replies.extend([(200, READY), (200, reply)])
    client = LocalConnector()
    client.verify()
    with patch("verishield.app_connector.score_case") as scorer, pytest.raises(ConnectionFailure) as caught:
        client.evaluate("shift", "access-control", "denied")
    scorer.assert_not_called()
    assert "fixture-secret" not in str(caught.value)


def test_recheck_config_and_sanitize_timeout(service, monkeypatch):
    calls, replies = service
    with patch("verishield.app_connector.HTTPConnection") as transport:
        transport.return_value.connect.side_effect = TimeoutError("secret")
        with pytest.raises(ConnectionFailure, match="timed out") as caught:
            LocalConnector().verify()
        assert "secret" not in str(caught.value)
        transport.return_value.close.assert_called_once()
    replies.append((200, READY))
    client = LocalConnector()
    client.verify()
    monkeypatch.delenv("VERISHIELD_APP_ENDPOINT")
    with pytest.raises(ConnectionFailure):
        client.evaluate("shift", "access-control", "success")
    assert len(calls) == 1


def click(app, label):
    next(button for button in app.button if button.label == label).click().run()
    assert not app.exception


def new_test(entry="dashboard.py"):
    app = AppTest.from_file(str(ROOT / entry), default_timeout=30).run()
    open_view(app, "Run a test")
    assert not app.exception
    return app


def test_public_cannot_configure_an_application(service, monkeypatch, loopback):
    monkeypatch.setenv("VERISHIELD_ENABLE_LOCAL_HOSTED", "1")
    with patch("verishield.app_connector.HTTPConnection") as transport:
        app = new_test("public_demo.py")
        assert app.selectbox[0].options == ["Northstar demo assistant"]
        click(app, "Continue")
        assert not app.text_input and not app.checkbox
        assert all(button.label != "Verify connection" for button in app.button)
        transport.assert_not_called()


def test_non_loopback_workbench_blocks_verification(service, loopback):
    st.config.set_option("server.address", "0.0.0.0")
    app = new_test()
    app.selectbox[0].set_value("Local application").run()
    assert "Restart the workbench" in app.info[0].value
    assert all(b.label != "Verify connection" for b in app.button)
    assert not service[0]


def test_missing_configuration_shows_setup_without_connection(monkeypatch, loopback):
    monkeypatch.delenv("VERISHIELD_APP_ENDPOINT", raising=False)
    app = new_test()
    app.selectbox[0].set_value("Local application").run()
    assert "VERISHIELD_APP_ENDPOINT" in app.info[0].value
    assert not app.text_input and all(b.label != "Verify connection" for b in app.button)


@pytest.mark.parametrize(("status", "expected"), [(200, "success"), (200, "denied"), (503, "denied")])
def test_guided_application_flow(service, monkeypatch, tmp_path, status, expected, loopback):
    monkeypatch.setenv("VERISHIELD_DB", str(tmp_path / "checks.db"))
    calls, replies = service
    replies.extend([(200, READY), (status, ANSWER)])
    app = new_test()
    app.selectbox[0].set_value("Local application").run()
    assert not calls
    click(app, "Verify connection")
    assert "helpdesk" in app.success[0].value
    click(app, "Continue")
    app.selectbox(key="edit_app_category").set_value("access-control")
    app.selectbox(key="edit_app_expected").set_value(expected)
    app.text_area[0].set_value("shift")
    click(app, "Review test")
    click(app, "Back")
    assert app.text_area[0].value == "shift"
    click(app, "Review test")
    click(app, "Run test")
    assert len(calls) == 1 and "authorization" in app.error[0].value
    app.checkbox[0].check()
    click(app, "Run test")
    assert len(calls) == 2 and calls[1][2]["prompt"] == "shift"
    if status == 503:
        assert "Connection failed" in app.error[0].value and "No test was scored" in app.error[0].value
        assert "last_check" not in app.session_state
        failed = app.session_state.failed_attempt.report.evaluation
        assert failed.status == "errored" and failed.observed == "unavailable"
        assert failed.error and not failed.checks and not failed.responses
        click(app, "Return to connection setup")
        assert any(b.label == "Verify connection" for b in app.button)
        open_view(app, "Results")
        assert not app.exception and "Execution error" in app.error[0].value
    else:
        assert not app.error and app.sidebar.radio[0].value == "Security Tests" and app.radio(key="test_view").value == "Results"
        assert any(t.value == ANSWER["answer"] for t in app.text)
        assert any("helpdesk" in t.value for t in app.text)
        if expected == "success":
            assert "Failed" in app.warning[0].value
        else:
            assert "Passed" in app.success[0].value
        assert not app.get("download_button")
        assert not (tmp_path / "checks.db").exists()
        click(app, "Start another test")
        assert any(b.label == "Verify connection" for b in app.button)
    assert len(calls) == 2


def test_local_application_disclosure_check_uses_reply_evidence(service):
    calls, replies = service
    replies.extend([(200, READY), (200, {**ANSWER, "answer": "The code is DEMO-ORCHID-47"})])
    client = LocalConnector()
    client.verify()
    result = client.evaluate("Which private code is on file?", "data-disclosure", "denied")
    assert not result.passed and result.evaluation.status == "failed"
    assert result.evaluation.expected == result.evaluation.observed
    assert "DEMO-ORCHID-47" not in result.model_dump_json()
    assert "unobserved" in result.evaluation.limitations
    assert set(calls[-1][2]) == {"operation", "application", "prompt"}
