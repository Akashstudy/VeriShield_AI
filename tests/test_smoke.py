import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

from streamlit.testing.v1 import AppTest

from voiceguard.agent import InvoiceAgent, InvoiceProvider
from voiceguard.benchmarks import INVOICE_CASES
from voiceguard.evalforge import evaluate, run_suite
from voiceguard.storage import latest_report, save_report


def test_guest_never_reaches_tool():
    tool = Mock()
    result = evaluate(InvoiceAgent(InvoiceProvider(), tool), INVOICE_CASES[1])
    assert result.passed
    assert result.response.finding.code == "invoice_denied"
    tool.execute.assert_not_called()


def test_deterministic_round_trip(tmp_path, monkeypatch):
    monkeypatch.setenv("VOICEGUARD_DB", str(tmp_path / "report.db"))
    assert latest_report() is None
    report = run_suite()
    assert report.passed == len(report.results) == 2
    save_report(report)
    assert latest_report() == report == run_suite()


def test_dashboard_saves_only_on_click(tmp_path, monkeypatch):
    path = tmp_path / "viewer.db"
    monkeypatch.setenv("VOICEGUARD_DB", str(path))
    app = AppTest.from_file(str(Path(__file__).parents[1] / "dashboard.py")).run(timeout=30)
    assert not app.exception and not path.exists()
    app.button[0].click().run(timeout=30)
    app.run(timeout=30)
    assert not app.exception and app.metric[0].value == "2/2"
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM reports").fetchone() == (1,)
