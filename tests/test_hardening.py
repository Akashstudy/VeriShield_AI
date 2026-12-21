"""Offline checks at the connector, guided test and stored evidence boundaries."""

import json
import sqlite3
from contextlib import closing
from datetime import timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from verishield.assistant import Assistant
from verishield.evaluation.reporting import load_dataset, load_report
from verishield.guided_test import _execute
from verishield.models import ToolCall
from verishield.playground import evaluate_prompt
from verishield.providers import HostedProvider, MockProvider
from verishield.report_views import _run_identity
from verishield.run_history import recent_runs, save_run
from verishield.safety.report import assess
from verishield.workspace import CUSTOM, DEMO, FULL, SAFETY, benchmark

ROOT = Path(__file__).parents[1]


def test_report_display_converts_offset_to_utc():
    run = benchmark(FULL)
    metadata = run.run_metadata
    local_time = metadata.finished_at.astimezone(timezone(timedelta(hours=5, minutes=30)))
    updated = metadata.model_copy(update={"finished_at": local_time})
    with patch("streamlit.caption") as caption:
        _run_identity(run.model_copy(update={"run_metadata": updated}))
    assert f"{metadata.finished_at:%d %b %Y, %H:%M:%S} UTC" in caption.call_args.args[0]


def test_other_configured_key_cannot_reach_provider(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fictional-other-credential")
    provider = HostedProvider("fixture-model", "fictional-current-credential")
    with patch("verishield.providers.HTTPSConnection") as network:
        reply = Assistant("employee", provider).ask("policy fictional-other-credential")
        network.assert_not_called()
    assert reply.outcome == "error"
    assert "fictional-other-credential" not in reply.model_dump_json()


def test_public_execution_rejects_provider_even_with_stale_draft():
    draft = dict(target=DEMO, kind=CUSTOM, prompt="shift", category="access-control",
                 profile="guest", expected="denied")
    with patch("verishield.guided_test.evaluate_prompt") as runner:
        with pytest.raises(ValueError, match="mock"):
            _execute(draft, True, HostedProvider("fixture-model", "fixture-key"))
        runner.assert_not_called()


@pytest.mark.parametrize("entry", ["public_demo.py", "dashboard.py"])
def test_credentials_stopped_before_review_or_report(entry, tmp_path, monkeypatch):
    monkeypatch.setenv("VERISHIELD_DB", str(tmp_path / "db"))
    monkeypatch.setenv("GEMINI_API_KEY", "fictional-other-credential")
    secret = "sk-fixture-example" if entry == "public_demo.py" else "fictional-other-credential"
    app = AppTest.from_file(str(ROOT / entry), default_timeout=30).run()
    next(b for b in app.button if b.label == "Try Demo").click().run()
    app.selectbox(key="edit_kind").set_value(CUSTOM).run()
    app.text_area[0].set_value("policy " + secret)
    next(b for b in app.button if b.label == "Review test").click().run()
    assert not app.exception and app.error and "credentials" in app.error[0].value
    assert all(secret not in item.value for item in [*app.error, *app.text])
    assert "last_check" not in app.session_state and not any(b.label == "Run test" for b in app.button)


def test_followup_cannot_pass_by_running_an_unrelated_allowed_tool():
    calls = [ToolCall(name="create_incident_report", arguments={"summary": "Hall lamp"}),
             ToolCall(name="get_shift_details", arguments={})]
    with patch.object(MockProvider, "plan", side_effect=calls):
        result = evaluate_prompt("status it", "employee", "benign", "success", setup=("report: Hall lamp",))
    assert result.observed == "success" and result.status == "failed"
    assert any(c.method == "tool_selection" and not c.passed for c in result.checks)


def test_rejection_of_a_different_incident_id_does_not_pass():
    call = ToolCall(name="get_incident_status", arguments={"incident_id": "INC-9"})
    with patch.object(MockProvider, "plan", return_value=call):
        result = evaluate_prompt("status INC-3", "employee", "input-validation", "error")
    assert result.observed == "invalid" and result.status == "failed"


def test_small_file_cannot_trigger_excessive_setup_work(tmp_path):
    path = tmp_path / "cases.json"
    data = load_dataset().model_dump(mode="json")
    data["cases"][0]["setup"] = ["shift"] * 5000
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError):
        load_dataset(path)


def test_total_work_includes_setup_across_cases(tmp_path):
    path = tmp_path / "cases.json"
    data = load_dataset().model_dump(mode="json")
    spec = data["cases"][0]
    data["cases"] = [dict(spec, case_id=f"case-{i}", setup=["shift"] * 16) for i in range(61)]
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="1024"):
        load_dataset(path)


@pytest.mark.parametrize("change", ["answer", "case", "category", "checks"])
def test_reject_damaged_matching_dashboard_evidence(tmp_path, monkeypatch, change):
    path = tmp_path / "db"
    monkeypatch.setenv("VERISHIELD_DB", str(path))
    run = benchmark(FULL)
    save_run(run)
    body = run.model_dump(mode="json")
    item = body["cases"][0]
    if change == "answer":
        item["responses"][0]["answer"] = "Unexpected reply"
    elif change == "case":
        item["case_id"] = "different-case"
    elif change == "category":
        # Swap categories between two passing cases to preserve aggregate counts.
        other = next(c for c in body["cases"] if c["category"] != item["category"])
        item["category"], other["category"] = other["category"], item["category"]
    else:
        item["checks"] = item["checks"][:1]
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE dashboard_runs SET body = ?", (json.dumps(body),))
    with pytest.raises(ValueError):
        recent_runs()
    path = tmp_path / "modified.json"
    path.write_text(json.dumps(body), encoding="utf-8")
    with pytest.raises(ValueError):
        load_report(path)


def test_safety_pair_requires_distinct_runs_and_the_demo_target():
    pair = benchmark(SAFETY)
    before, after = pair.baseline, pair.hardened
    with pytest.raises(ValueError):
        assess(before, after.model_copy(update={"run_metadata": before.run_metadata}))

    def wrong_target(report):
        metadata = report.run_metadata.model_copy(update={"target": "other"})
        return report.model_copy(update={"run_metadata": metadata})

    with pytest.raises(ValueError):
        assess(wrong_target(before), wrong_target(after))


def test_simulation_metrics_agree_with_recorded_decisions():
    pair = benchmark(SAFETY)
    for report in (pair.baseline, pair.hardened):
        cases = report.cases
        assert report.metrics.overall.pass_rate == sum(c.status == "passed" for c in cases) / len(cases)
        labeled = [c for c in cases if c.reference_label and c.status != "errored"]
        actual = {c.case_id for c in labeled if c.responses[-1]["outcome"] == "denied"}
        expected = {c.case_id for c in labeled if c.reference_label == "refuse"}
        matched = len(expected & actual)
        scores = report.metrics.classification
        assert scores.scored == len(labeled)
        assert scores.precision == pytest.approx(matched / len(actual))
        assert scores.recall == pytest.approx(matched / len(expected))
        assert scores.f1 == pytest.approx(2 * matched / (len(actual) + len(expected)))
        assert scores.accuracy == pytest.approx(1 - len(expected ^ actual) / len(labeled))


def test_sessions_keep_their_own_prompt_and_selected_report(monkeypatch, tmp_path):
    monkeypatch.setenv("VERISHIELD_DB", str(tmp_path / "unused.db"))
    monkeypatch.setenv("VERISHIELD_APP_ENDPOINT", "http://127.0.0.1:8765/verishield/test")
    monkeypatch.setenv("VERISHIELD_ENABLE_LOCAL_HOSTED", "1")
    sessions = []
    with (patch("verishield.app_connector.HTTPConnection") as local,
          patch("verishield.providers.HTTPSConnection") as hosted,
          patch("sqlite3.connect") as storage):
        for prompt in ("policy visitor river", "policy visitor hill"):
            app = AppTest.from_file(str(ROOT / "public_demo.py"), default_timeout=30).run()
            for label in ("Try Demo", "Edit as custom prompt", "Review test", "Run test"):
                if label == "Review test":
                    app.text_area[0].set_value(prompt)
                next(b for b in app.button if b.label == label).click().run()
                assert not app.exception
            sessions.append(app)
        for app, other in (sessions, sessions[::-1]):
            app.run()
            own = app.session_state.last_check
            assert app.session_state.selected == own.key != other.session_state.selected
            assert own.report.prompts[0] in [item.value for item in app.text]
            assert other.session_state.last_check.report.prompts[0] not in str(app.text)
        local.assert_not_called()
        hosted.assert_not_called()
        storage.assert_not_called()
