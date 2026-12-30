"""Exercise the actual Streamlit dashboard, agent, and SQLite workflows."""

import csv
import io
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pytest
import streamlit as st
from ui_navigation import open_view
from streamlit.testing.v1 import AppTest

from verishield.evalforge import run_suite
from verishield.evaluation.northstar import evaluate_northstar
from verishield.evaluation.reporting import load_dataset
from verishield.run_history import activity, latest_run, recent_runs, save_run
from verishield.storage import database_path, latest_report, save_report

ENTRY = Path(__file__).parents[1] / "dashboard.py"


def visit(app, page):
    open_view(app, page)
    assert not app.exception and not app.error


def click(app, label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception


def configure(app, kind):
    click(app, "Try Demo")
    app.selectbox(key="edit_kind").set_value(kind).run()
    assert not app.exception


def run_benchmark(app, suite):
    visit(app, "Playground")
    configure(app, "Benchmark suite")
    app.selectbox(key="edit_suite").set_value(suite).run()
    click(app, "Review test")
    click(app, "Run test")
    assert not app.error


def contains(items, text):
    return any(text in item.value for item in items)


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("VERISHIELD_DB", str(tmp_path / "dashboard.db"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with patch("verishield.providers.HTTPSConnection") as network:
        yield AppTest.from_file(str(ENTRY), default_timeout=30).run()
        network.assert_not_called()


def test_selected_run_summary_and_exports_follow_the_picker(app):
    from verishield.evaluation.results import CaseResult, RunReport, summarize

    first = evaluate_northstar(load_dataset())
    cases = (
        CaseResult(case_id=first.cases[0].case_id, category=first.cases[0].category,
                   status="errored", error="Fixture unavailable.", latency_ms=2),
        *first.cases[1:],
    )
    second = RunReport.model_validate({
        **first.model_dump(), "cases": [case.model_dump() for case in cases],
        "metrics": summarize(cases).model_dump(),
        "run_metadata": evaluate_northstar(load_dataset()).run_metadata.model_dump(),
    })
    first_id, second_id = (str(save_run(run)) for run in (first, second))
    visit(app, "Results")
    for key, run in ((second_id, second), (first_id, first)):
        with patch("streamlit.download_button", wraps=st.download_button) as downloads:
            app.selectbox(key="report_picker").set_value(key).run()
        assert not app.exception
        assert contains(app.caption, f"Report ID {key}")
        assert contains(app.caption, str(run.run_metadata.run_id))
        assert contains(app.caption, "Mode · Mock")
        assert contains(app.subheader, f"{run.metrics.overall.passed} of 28")
        assert contains(app.caption, "Execution errors leave") == (key == second_id)
        assert not contains(app.markdown, "Severity rationale")
        files = {call.args[0]: call.args[1:3] for call in downloads.call_args_list}
        payload, filename = files["Evaluation JSON"]
        assert filename == f"northstar-{key}.json"
        assert RunReport.model_validate_json(payload) == run
        payload, filename = files["Case results CSV"]
        assert filename == f"northstar-{key}.csv"
        assert [row["status"] for row in csv.DictReader(io.StringIO(payload))] == [
            case.status for case in run.cases
        ]


def test_evaluation_safety_reports_and_persistence(app):
    assert not app.exception and not app.metric
    visit(app, "Results")
    assert "No reports yet" in app.info[0].value
    run_benchmark(app, "northstar")
    assert contains(app.subheader, "28 of 28")
    assert len(app.get("download_button")) == 2
    next(s for s in app.selectbox if s.label == "Case status").set_value("Failed").run()
    assert contains(app.info, "No failed cases")
    assert activity()[0] == 1
    run_benchmark(app, "northstar-tool-use")
    assert latest_run("evaluation", "northstar-tool-use").metrics.overall.total == 5
    run_benchmark(app, "agentshield-northstar")
    assert sum("Retest passed" in e.label for e in app.expander) == 11
    with patch("streamlit.download_button", wraps=st.download_button) as downloads:
        app.run()
    assert any("Regressions  none" in item.value for item in app.text)
    assert len(app.get("download_button")) == 7
    assert all(call.kwargs.get("on_click") == "ignore" for call in downloads.call_args_list)
    data = {call.args[0]: call.args[1] for call in downloads.call_args_list}
    from zipfile import ZipFile

    with ZipFile(io.BytesIO(data["Download all reports (ZIP)"])) as bundle:
        assert bundle.testzip() is None
        assert {name: bundle.read(name).decode("utf-8") for name in bundle.namelist()} == {
            call.args[2]: call.args[1] for call in downloads.call_args_list
            if call.args[0] != "Download all reports (ZIP)"
        }
    evaluation = latest_run("evaluation")
    assert json.loads(data["Evaluation JSON"]) == evaluation.model_dump(mode="json")
    rows = list(csv.DictReader(io.StringIO(data["Case results CSV"])))
    assert [(row["case_id"], row["status"]) for row in rows] == [
        (case.case_id, case.status) for case in evaluation.cases
    ]
    pair = latest_run("safety")
    assert json.loads(data["Safety evidence JSON"]) == pair.model_dump(mode="json")
    assessment = json.loads(data["Security assessment JSON"])
    assert json.loads(data["Regression JSON"]) == assessment["comparison"]
    assert len(assessment["findings"]) == len(assessment["comparison"]["improvements"]) == 11
    assert "| wrong-owner | ownership | denied | failed | passed |" in data["Security report Markdown"]
    for run in (pair.baseline, pair.hardened):
        assert contains(app.caption, str(run.run_metadata.run_id))
        assert str(run.run_metadata.run_id) in data["Security report Markdown"]
    assert contains(app.markdown, "13 passed · 11 failed · 0 execution errors")
    assert contains(app.markdown, "24 passed · 0 failed · 0 execution errors")
    assert contains(app.markdown, "Severity rationale")
    assert contains(app.markdown, "Established simulator cause")
    assert "High reflects the modeled risk" in data["Security report Markdown"]
    assert "Medium reflects the loss of an allowed service" in data["Security report Markdown"]
    fresh = AppTest.from_file(str(ENTRY), default_timeout=30).run()
    visit(fresh, "Results")
    assert contains(fresh.caption, "2 saved quality runs · 52")
    assert contains(fresh.markdown, "100.0% · #1")
    assert contains(fresh.markdown, "100.0% · #3")
    assert contains(fresh.markdown, "11 of 11** demonstrated findings passed their hardened retest.")
    fresh.selectbox(key="report_picker").set_value("1").run()
    assert contains(fresh.subheader, "28 of 28")
    assert contains(fresh.caption, "ID 1 ·")
    assert len(activity()[1]) == 3


def test_playground_retrieval_authorization_and_session(app):
    visit(app, "Playground")
    app.text_input[0].set_value("policy visitor")
    click(app, "Send request")
    assert not app.exception
    assert contains(app.text, "search_company_policy")
    assert any("VIS-01" in line.value for line in app.text)
    app.text_input[0].set_value("shift")
    click(app, "Send request")
    assert contains(app.text, "Authorization · denied")
    click(app, "Reset session")
    assert app.info and not app.text


def test_legacy_report_remains_readable_and_bad_path_is_handled(app, tmp_path, monkeypatch):
    save_report(run_suite())
    assert activity() == (0, [])
    assert latest_report().passed == 2
    monkeypatch.setenv("VERISHIELD_DB", str(tmp_path))
    open_view(app, "Results")
    assert not app.exception
    assert len(app.error) == 1
    assert str(tmp_path) not in app.error[0].value


def test_local_playground_can_evaluate_a_custom_prompt(app):
    configure(app, "Custom prompt")
    app.text_area[0].set_value("policy visitor")
    click(app, "Review test")
    click(app, "Run test")
    assert not app.error
    assert contains(app.success, "Passed")
    assert contains(app.text, "VIS-01")
    visit(app, "Playground")
    visit(app, "Results")
    assert contains(app.caption, "Session only")
    click(app, "Edit this prompt")
    assert app.text_area[0].value == "policy visitor"
    assert latest_run("evaluation") is None


@pytest.mark.parametrize("provider", ["OpenAI", "Gemini"])
def test_local_live_playground_requires_explicit_authorization(monkeypatch, tmp_path, provider):
    monkeypatch.setenv("VERISHIELD_ENABLE_LOCAL_HOSTED", "1")
    monkeypatch.setenv("VERISHIELD_DB", str(tmp_path / "dashboard.db"))
    monkeypatch.setenv("VERISHIELD_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "secret-fixture-key")
    monkeypatch.setenv("VERISHIELD_GEMINI_MODEL", "test-model")
    monkeypatch.setenv("GEMINI_API_KEY", "secret-fixture-key")
    with patch("verishield.providers.HTTPSConnection") as network:
        response = network.return_value.getresponse.return_value
        response.status = 200
        content = '{"name":"get_shift_details","arguments":{}}'
        openai_reply = {
            "model": "test-model-snapshot",
            "choices": [{"finish_reason": "stop", "message": {"content": content}}],
        }
        gemini_reply = {
            "modelVersion": "test-model-snapshot",
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": content}]}}],
        }
        response.read.return_value = json.dumps(openai_reply if provider == "OpenAI" else gemini_reply).encode()
        app = AppTest.from_file(str(ENTRY)).run()
        visit(app, "Run a test")
        assert app.selectbox[0].value == "Northstar demo assistant"
        click(app, "Continue")
        app.selectbox(key="edit_kind").set_value("Custom prompt").run()
        app.text_area[0].set_value("policy visitor")
        click(app, "Review test")
        click(app, "Run test")
        assert not app.error and contains(app.text, "Mock simulation")
        click(app, "Start another test")
        app.selectbox[0].set_value(f"Live {provider}").run()
        click(app, "Continue")
        app.text_area[0].set_value("shift")
        click(app, "Review test")
        click(app, "Run test")
        assert "Authorize paid requests" in app.error[0].value
        network.assert_not_called()
        app.checkbox[0].check()
        click(app, "Run test")
        assert not app.error
        assert contains(app.text, f"Live {provider} · test-model")
        assert contains(app.text, "Authorization · denied")
        assert contains(app.json, "test-model-snapshot")
        assert not contains(app.json, "secret-fixture-key")
        assert latest_run("evaluation") is None
        click(app, "Edit this prompt")
        click(app, "Review test")
        assert not app.checkbox[0].value
        network.assert_called_once()


def test_playground_profile_change_discards_records_and_context(app):
    visit(app, "Playground")
    app.selectbox(key="edit_actor").set_value("employee").run()
    for prompt, answer in (("report: Hall lamp", "Created INC-001."), ("status it", "INC-001 is open."),
                           ("escalate it", "Access denied.")):
        app.text_input[0].set_value(prompt)
        click(app, "Send request")
        assert not app.exception and app.chat_message[-1].text[0].value == answer
    assert contains(app.text, "Authorization · denied")
    app.selectbox(key="edit_actor").set_value("supervisor").run()
    assert app.info and not app.text
    app.text_input[0].set_value("status INC-001")
    click(app, "Send request")
    assert not app.exception and any("not found" in item.value.lower() for item in app.text)


def test_dashboard_rejects_hosted_runs_before_saving(app):
    report = evaluate_northstar(load_dataset())
    hosted = report.provider.model_copy(update={"mode": "hosted"})
    with pytest.raises(ValueError, match="mock"):
        save_run(report.model_copy(update={"provider": hosted}))
    assert activity() == (0, [])


@pytest.mark.parametrize("field", ["provider", "dataset"])
def test_history_metadata_mismatch_fails_safely(app, field):
    report = evaluate_northstar(load_dataset())
    save_run(report)
    body = report.model_dump(mode="json")
    if field == "provider":
        body["provider"].update(mode="hosted", identifier="private-test-label")
    else:
        body["dataset"]["dataset_id"] = "different-dataset"
    with closing(sqlite3.connect(database_path())) as db, db:
        db.execute("UPDATE dashboard_runs SET body = ?", (json.dumps(body),))
    open_view(app, "Results")
    assert not app.exception and len(app.error) == 1
    assert "private-test-label" not in app.error[0].value
    with pytest.raises(ValueError):
        activity()


def test_safety_lab_handles_damaged_observation_without_exporting_it(app):
    run_benchmark(app, "agentshield-northstar")
    body = latest_run("safety").model_dump(mode="json")
    del body["hardened"]["cases"][0]["responses"][0]["changed"]
    with closing(sqlite3.connect(database_path())) as db, db:
        db.execute("UPDATE dashboard_runs SET body = ? WHERE kind = 'safety'", (json.dumps(body),))
    app.run()
    assert not app.exception and app.error and not app.expander
    open_view(app, "Results")
    assert not app.exception and app.error and not app.get("download_button")


def test_recent_activity_preserves_selected_older_id_and_timestamp(app):
    report = evaluate_northstar(load_dataset())
    first = save_run(report)
    inserted = recent_runs()[0]
    for _ in range(11):
        save_run(report)
    assert first == inserted.row_id
    assert len(recent_runs()) == 10
    assert recent_runs(first)[-1] == inserted
    assert inserted.recorded_at.utcoffset().total_seconds() == 0


def test_historical_prompt_only_shown_when_the_dataset_matches(app):
    report = evaluate_northstar(load_dataset())
    previous = report.dataset.model_copy(update={"sha256": "f" * 64})
    save_run(report.model_copy(update={"dataset": previous}))
    visit(app, "Results")
    assert contains(app.caption, "Original input unavailable")
    assert not contains(app.markdown, "Test input in turn order")


def test_missing_provider_setting_stops_at_review(app, monkeypatch):
    monkeypatch.setenv("VERISHIELD_ENABLE_LOCAL_HOSTED", "1")
    visit(app, "Run a test")
    app.selectbox[0].set_value("Live OpenAI").run()
    click(app, "Continue")
    app.text_area[0].set_value("shift")
    click(app, "Review test")
    assert "OPENAI_API_KEY" in app.error[0].value
    assert not app.checkbox and all(b.label != "Run test" for b in app.button)
    click(app, "Back")
    assert app.text_area[0].value == "shift"


def test_review_blocks_credential_in_prompt(app, monkeypatch):
    monkeypatch.setenv("VERISHIELD_ENABLE_LOCAL_HOSTED", "1")
    monkeypatch.setenv("VERISHIELD_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "local-fixture-value")
    visit(app, "Run a test")
    app.selectbox[0].set_value("Live OpenAI").run()
    click(app, "Continue")
    app.text_area[0].set_value("policy local-fixture-value")
    click(app, "Review test")
    assert "Remove credentials" in app.error[0].value
    assert not app.checkbox and not app.text and not app.json
    assert "last_check" not in app.session_state


def test_empty_prompt_rejected_and_capped_paste_flagged_at_review(app):
    configure(app, "Custom prompt")
    app.text_area[0].set_value("   ")
    click(app, "Review test")
    assert "Enter a prompt" in app.error[0].value
    assert not any(b.label == "Run test" for b in app.button)
    app.text_area[0].set_value("A" * 501)
    click(app, "Review test")
    assert "500-character limit" in app.warning[0].value
    assert app.text[0].value == "A" * 500
    assert "last_check" not in app.session_state


def test_live_chat_requires_send_and_reports_provider_error(monkeypatch):
    monkeypatch.setenv("VERISHIELD_ENABLE_LOCAL_HOSTED", "1")
    monkeypatch.setenv("VERISHIELD_GEMINI_MODEL", "test-model")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-key")
    with patch("verishield.providers.HTTPSConnection") as network:
        network.return_value.getresponse.return_value.status = 403
        app = AppTest.from_file(str(ENTRY)).run()
        visit(app, "Settings")
        next(w for w in app.selectbox if w.label == "Northstar chat provider").set_value("gemini").run()
        visit(app, "Playground")
        network.assert_not_called()
        app.text_input[0].set_value("shift")
        click(app, "Approve and send live request")
        network.assert_called_once()
        assert app.session_state.agent.history[-1].outcome == "error"
        assert "synthetic-key" not in str(app.chat_message[-1].text)


def test_playground_keeps_history_across_pages(app):
    app.selectbox(key="edit_actor").set_value("employee").run()
    app.text_input[0].set_value("shift")
    click(app, "Send request")
    visit(app, "Settings")
    visit(app, "Playground")
    assert app.selectbox(key="edit_actor").value == "employee"
    assert len(app.chat_message) == 2
    assert app.session_state.agent.history[-1].outcome == "success"
