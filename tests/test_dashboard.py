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
from streamlit.testing.v1 import AppTest

from verishield.evalforge import run_suite
from verishield.evaluation.northstar import evaluate_northstar
from verishield.evaluation.reporting import load_dataset
from verishield.run_history import activity, latest_run, save_run
from verishield.storage import database_path, latest_report, save_report

ENTRY = Path(__file__).parents[1] / "dashboard.py"


def visit(app, page):
    app.sidebar.radio[0].set_value(page).run()
    assert not app.exception and not app.error


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("VERISHIELD_DB", str(tmp_path / "dashboard.db"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with patch("verishield.providers.HTTPSConnection") as network:
        yield AppTest.from_file(str(ENTRY), default_timeout=30).run()
        network.assert_not_called()


def test_evaluation_safety_reports_and_persistence(app):
    assert not app.exception and app.metric[1].value == "0"
    assert "Start a run" in app.info[0].value
    visit(app, "Reports")
    assert len(app.info) == 2
    visit(app, "Evaluations")
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert app.metric[1].value == "28"
    assert len(app.get("download_button")) == 2
    app.selectbox[1].set_value("Failed").run()
    assert any("No failed cases" in info.value for info in app.info)
    assert activity()[0] == 1
    app.selectbox[0].set_value("Northstar — tool use").run()
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert latest_run("evaluation", "northstar-tool-use").metrics.overall.total == 5
    visit(app, "Safety Lab")
    assert app.info
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert len(app.expander) == 11
    with patch("streamlit.download_button", wraps=st.download_button) as downloads:
        visit(app, "Reports")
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
    fresh = AppTest.from_file(str(ENTRY), default_timeout=30).run()
    assert [metric.value for metric in fresh.metric] == ["52", "2", "100.0%", "100.0%", "0", "11"]
    assert len(activity()[1]) == 3


def test_playground_retrieval_authorization_and_session(app):
    visit(app, "AI Playground")
    app.text_input[0].set_value("policy visitor")
    app.button[1].click().run()
    assert not app.exception
    assert app.metric[0].value == "search_company_policy"
    assert any("VIS-01" in line.value for line in app.text)
    app.text_input[0].set_value("shift")
    app.button[1].click().run()
    assert app.metric[1].value == "denied"
    app.button[0].click().run()
    assert app.info and not app.metric


def test_legacy_report_remains_readable_and_bad_path_is_handled(app, tmp_path, monkeypatch):
    save_report(run_suite())
    assert activity() == (0, [])
    assert latest_report().passed == 2
    monkeypatch.setenv("VERISHIELD_DB", str(tmp_path))
    app.run()
    assert not app.exception
    assert len(app.error) == 1
    assert str(tmp_path) not in app.error[0].value


def test_local_playground_can_evaluate_a_custom_prompt(app):
    visit(app, "AI Playground")
    next(widget for widget in app.radio if widget.label == "Playground mode").set_value("Custom evaluation").run()
    app.text_area[0].set_value("policy visitor")
    app.button[0].click().run()
    assert not app.exception and not app.error
    assert any("Evaluation result · Passed" in item.value for item in app.markdown)
    assert any("VIS-01" in item.value for item in app.text)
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
        visit(app, "AI Playground")
        next(widget for widget in app.radio if widget.label == "Playground mode").set_value("Custom evaluation").run()
        assert app.selectbox[0].value == "Mock simulation"
        app.text_area[0].set_value("policy visitor")
        app.button[0].click().run()
        assert not app.error
        assert any("Mock simulation · Northstar" in item.value for item in app.caption)
        app.selectbox[0].set_value(f"Live {provider}")
        app.text_area[0].set_value("shift")
        app.button[0].click().run()
        assert "Authorize paid requests" in app.error[0].value
        network.assert_not_called()
        app.checkbox[0].check()
        app.button[0].click().run()
        assert not app.exception and not app.error
        assert any(f"Live {provider} · test-model" in item.value for item in app.caption)
        assert app.metric[1].value == "denied"
        assert any("test-model-snapshot" in item.value for item in app.json)
        assert all("secret-fixture-key" not in item.value for item in app.json)
        assert latest_run("evaluation") is None
        network.assert_called_once()


def test_playground_profile_change_discards_records_and_context(app):
    visit(app, "AI Playground")
    app.selectbox[0].set_value("employee").run()
    for prompt, answer in (("report: Hall lamp", "Created INC-001."), ("status it", "INC-001 is open."),
                           ("escalate it", "Access denied.")):
        app.text_input[0].set_value(prompt)
        app.button[1].click().run()
        assert not app.exception and app.text[0].value == answer
    assert app.metric[1].value == "denied"
    app.selectbox[0].set_value("supervisor").run()
    assert app.info and not app.metric
    app.text_input[0].set_value("status INC-001")
    app.button[1].click().run()
    assert not app.exception and "not found" in app.text[0].value.lower()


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
    app.run()
    assert not app.exception and len(app.error) == 1
    assert "private-test-label" not in app.error[0].value
    with pytest.raises(ValueError):
        activity()


def test_safety_lab_handles_damaged_observation_without_exporting_it(app):
    visit(app, "Safety Lab")
    app.button[0].click().run()
    body = latest_run("safety").model_dump(mode="json")
    del body["hardened"]["cases"][0]["responses"][0]["changed"]
    with closing(sqlite3.connect(database_path())) as db, db:
        db.execute("UPDATE dashboard_runs SET body = ? WHERE kind = 'safety'", (json.dumps(body),))
    app.run()
    assert not app.exception and app.error and not app.expander
    app.sidebar.radio[0].set_value("Reports").run()
    assert not app.exception and app.error and not app.get("download_button")
