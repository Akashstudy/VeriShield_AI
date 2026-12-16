"""Exercise the actual Streamlit dashboard, agent, and SQLite workflows."""

from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from voiceguard.evalforge import run_suite
from voiceguard.run_history import activity, latest_run
from voiceguard.storage import latest_report, save_report

ENTRY = Path(__file__).parents[1] / "dashboard.py"


def visit(app, page):
    app.sidebar.radio[0].set_value(page).run()
    assert not app.exception and not app.error


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("VOICEGUARD_DB", str(tmp_path / "dashboard.db"))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with patch("voiceguard.providers.HTTPSConnection") as network:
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
    visit(app, "Reports")
    assert any("Regressions  none" in item.value for item in app.text)
    assert len(app.get("download_button")) == 6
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
    monkeypatch.setenv("VOICEGUARD_DB", str(tmp_path))
    app.run()
    assert not app.exception
    assert len(app.error) == 1
    assert str(tmp_path) not in app.error[0].value
