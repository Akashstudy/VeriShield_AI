import json
import sys
from unittest.mock import patch

import pytest

from verishield.evaluation.__main__ import main
from verishield.evaluation.reporting import load_report


def test_bundled_cli_and_report_comparison_remain_offline(monkeypatch, tmp_path, capsys):
    baseline, candidate = (tmp_path / f"{name}.json" for name in ("baseline", "candidate"))
    with patch("verishield.providers.HTTPSConnection") as network:
        for path in (baseline, candidate):
            monkeypatch.setattr(sys, "argv", ["evaluation", "run", "--output", str(path)])
            assert main() == 0
        monkeypatch.setattr(sys, "argv", ["evaluation", "compare", str(baseline), str(candidate)])
        assert main() == 0
        network.assert_not_called()
    report = load_report(baseline)
    assert report.provider.mode == "mock"
    assert report.run_metadata.target == "northstar"
    assert report.run_metadata.run_id != load_report(candidate).run_metadata.run_id
    assert report.metrics.overall.passed == 28
    assert report.metrics.classification.scored == 11
    assert [
        case.model_dump(exclude={"latency_ms"}) for case in report.cases
    ] == [
        case.model_dump(exclude={"latency_ms"}) for case in load_report(candidate).cases
    ]
    assert "Regressions  none" in capsys.readouterr().out


def test_hosted_configuration_is_explicit_and_does_not_record_key(monkeypatch, tmp_path):
    dataset = tmp_path / "dataset.json"
    dataset.write_text(json.dumps({
        "dataset_id": "example", "version": "1",
        "cases": [{"case_id": "case", "category": "help", "profile": "guest",
                   "description": "Expect guidance.", "prompt": "hello",
                   "expected_outcome": "help", "checks": [{"method": "structured_output"}]}],
    }), encoding="utf-8")
    report = tmp_path / "report.json"
    monkeypatch.setenv("VERISHIELD_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-key")
    monkeypatch.setattr(sys, "argv", [
        "evaluation", "run", "--hosted", "--dataset", str(dataset), "--output", str(report),
    ])
    with patch("verishield.providers.HTTPSConnection") as network:
        reply = network.return_value.getresponse.return_value
        reply.status = 200
        reply.read.return_value = json.dumps({
            "choices": [{"finish_reason": "stop", "message": {
                "content": '{"name":"help","arguments":{}}',
            }}],
        }).encode()
        assert main() == 0
        network.assert_called_once()
    assert load_report(report).provider.identifier == "openai-chat/test-model"
    assert load_report(report).provider.mode == "hosted"
    assert load_report(report).cases[0].responses[0]["provider_calls"][0]["phase"] == "planning"
    assert "fixture-key" not in report.read_text(encoding="utf-8")


def test_missing_dataset_and_invalid_hosted_configuration_exit_cleanly(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    for options in (["--dataset", str(tmp_path / "missing.json")], ["--hosted"]):
        monkeypatch.setattr(sys, "argv", ["evaluation", "run", *options])
        with pytest.raises(SystemExit) as error:
            main()
        assert error.value.code == 2
