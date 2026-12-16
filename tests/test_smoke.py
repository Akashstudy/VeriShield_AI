from unittest.mock import Mock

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
