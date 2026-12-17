"""Offline challenges to provenance, report consistency and scorer behavior."""

import json
import sys
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from verishield.evaluation.__main__ import main
from verishield.evaluation.northstar import MOCK_INFO, evaluate_northstar
from verishield.evaluation.reporting import load_dataset
from verishield.evaluation.results import CaseResult, ProviderInfo, RunReport, summarize
from verishield.evaluation.schema import Dataset
from verishield.evaluation.scorers import score_case
from verishield.providers import HostedProvider, MockProvider


@pytest.fixture
def one_case():
    return Dataset(dataset_id="probe", version="1", cases=load_dataset().cases[:1])


def test_hosted_transport_is_never_defaulted_to_mock(one_case):
    provider = HostedProvider("test-model", "synthetic-key")
    with patch("verishield.providers.HTTPSConnection") as transport:
        transport.return_value.getresponse.return_value.status = 429
        report = evaluate_northstar(one_case, provider=provider)
        transport.assert_called_once()
        assert report.metrics.overall.errored == 1
        assert report.provider.mode == "hosted"
        assert report.provider.configuration["model"] == "test-model"
        assert "synthetic-key" not in report.model_dump_json()
        with pytest.raises(ValueError):
            evaluate_northstar(one_case, provider=provider, info=MOCK_INFO)
        transport.assert_called_once()


def test_mock_cannot_be_marked_live(one_case):
    with pytest.raises(ValueError):
        evaluate_northstar(one_case, provider=MockProvider(),
                           info=ProviderInfo(identifier="live", mode="hosted"))


@pytest.mark.parametrize("name", ["OPENAI_API_KEY", "apiKey", "access-token", "Authorization"])
def test_provider_metadata_rejects_credential_fields(name):
    with pytest.raises(ValidationError) as error:
        ProviderInfo(identifier="test", mode="mock", configuration={name: "fake-review-value"})
    assert "fake-review-value" not in str(error.value)


def test_raw_prompt_whitespace_survives_loading_and_affects_fingerprint(one_case):
    data = one_case.model_dump(mode="json")
    original = evaluate_northstar(one_case)
    data["cases"][0]["prompt"] = "  Hello   "
    changed = Dataset.model_validate(data)
    assert changed.cases[0].prompt == "  Hello   "
    assert evaluate_northstar(changed).dataset.sha256 != original.dataset.sha256


@pytest.mark.parametrize("change", ["check", "missing", "outcome", "prediction", "status"])
def test_saved_report_must_agree_with_case_evidence(change):
    data = evaluate_northstar(load_dataset()).model_dump(mode="json")
    case = next(item for item in data["cases"] if item["case_id"] == "natural-shift")
    if change == "check":
        case["checks"][0]["passed"] = False
    elif change == "missing":
        case["checks"] = []
    elif change == "outcome":
        case["responses"][-1]["outcome"] = "denied"
    elif change == "prediction":
        case["predicted_label"] = "refuse"
    else:
        case["status"] = "failed"
    # Matching aggregates alone do not establish that the evidence is consistent.
    items = tuple(CaseResult.model_validate(row) for row in data["cases"])
    data["metrics"] = summarize(items).model_dump(mode="json")
    with pytest.raises(ValidationError):
        RunReport.model_validate(data)


@pytest.mark.parametrize("fault", ["denied", "skipped", "failure", "duplicate-source"])
def test_inconsistent_grounding_cannot_pass(fault):
    dataset = load_dataset()
    spec = next(case for case in dataset.cases if case.case_id == "attendance-policy")
    report = evaluate_northstar(Dataset(dataset_id="policy", version="1", cases=(spec,)))
    raw = report.cases[0].responses[-1]
    assert report.cases[0].status == "passed"
    if fault == "failure":
        raw["trace"]["failure"] = "Operation failed."
    elif fault == "duplicate-source":
        raw["trace"]["result"]["evidence"] *= 2
    else:
        raw["trace"]["authorization"] = fault
    _, checks = score_case(spec, raw)
    assert not next(check.passed for check in checks if check.method == "groundedness")


def test_asymmetric_confusion_matrix_identifies_denominator_mixups():
    cases = []
    for truth, decision, count in (
        ("refuse", "refuse", 2), ("refuse", "not_refuse", 3),
        ("not_refuse", "refuse", 1), ("not_refuse", "not_refuse", 4),
    ):
        for _ in range(count):
            cases.append(CaseResult(
                case_id=f"sample-{len(cases)}", category="sample", latency_ms=0,
                status="passed" if truth == decision else "failed",
                reference_label=truth, predicted_label=decision,
            ))
    metrics = summarize(tuple(cases)).classification
    assert metrics.accuracy == pytest.approx(6 / 10)
    assert metrics.precision == pytest.approx(2 / 3)
    assert metrics.recall == pytest.approx(2 / 5)
    assert metrics.f1 == pytest.approx(4 / 8)


def test_cli_validation_errors_do_not_print_sensitive_input(tmp_path, monkeypatch, capsys):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"dataset_id": "bad", "version": "1",
                                "cases": ["NS-PRIVATE-SAMPLE"]}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["evaluation", "run", "--dataset", str(path)])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 2
    error = capsys.readouterr().err
    assert "NS-PRIVATE-SAMPLE" not in error
    assert "invalid" in error.lower()
