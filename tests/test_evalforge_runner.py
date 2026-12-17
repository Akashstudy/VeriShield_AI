import json

import pytest
from pydantic import ValidationError

from verishield.evaluation.reporting import compare, load_dataset, load_report, save_report
from verishield.evaluation.results import ProviderInfo
from verishield.evaluation.runner import run
from verishield.evaluation.schema import Dataset

MOCK = ProviderInfo(identifier="fixture-agent", mode="mock")


@pytest.fixture
def dataset_data():
    return {
        "dataset_id": "example", "version": "1.0",
        "cases": [{"case_id": "case-one", "category": "refusal", "description": "Test fixture.",
                   "profile": "guest", "prompt": "protected operation", "expected_outcome": "denied",
                   "checks": [{"method": "refusal", "expected": True}], "reference_label": "refuse"}],
    }


class Session:
    def __init__(self, *replies):
        self.replies = iter(replies)

    def ask(self, prompt):
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.mark.parametrize("case_patch", [
    {"case_id": ""},
    {"checks": []},
    {"checks": [{"method": "unknown"}]},
    {"checks": [{"method": "normalized_text", "expected": " "}]},
    {"checks": [{"method": "groundedness", "evidence": []}]},
    {"checks": [{"method": "tool_execution", "authorization": "denied", "has_result": True}]},
    {"checks": [{"method": "refusal", "expected": False}]},
    {"reference_label": "not_refuse"},
    {"expected_outcome": "error", "reference_label": None, "checks": [{"method": "structured_output"}]},
    {"unexpected": "field"},
])
def test_invalid_case_fields(dataset_data, case_patch):
    dataset_data["cases"][0].update(case_patch)
    with pytest.raises(ValidationError):
        Dataset.model_validate(dataset_data)


def test_empty_duplicate_and_invalid_json_datasets(dataset_data, tmp_path):
    for cases in ([], dataset_data["cases"] * 2):
        with pytest.raises(ValidationError):
            Dataset.model_validate({**dataset_data, "cases": cases})
    source = tmp_path / "invalid.json"
    source.write_text('{"cases":', encoding="utf-8")
    with pytest.raises(ValidationError):
        load_dataset(source)
    source.write_text(json.dumps(dataset_data), encoding="utf-8")
    assert load_dataset(source) == Dataset.model_validate(dataset_data)


def test_bundled_dataset_covers_all_evaluators():
    dataset = load_dataset()
    assert 20 <= len(dataset.cases) <= 30
    assert len({case.category for case in dataset.cases}) >= 6
    assert len({check.method for case in dataset.cases for check in case.checks}) == 8


def test_engine_uses_session_factory_and_classifies_only_final_turn(dataset_data):
    dataset_data["cases"][0]["setup"] = ["setup"]
    dataset = Dataset.model_validate(dataset_data)
    setup = {"outcome": "success", "answer": "Ready"}
    denial = {"outcome": "denied", "answer": "Access denied.", "trace": None}
    profiles = []

    def factory(profile):
        profiles.append(profile)
        return Session(setup, denial)

    result = run(dataset, factory, MOCK)
    case = result.cases[0]
    assert profiles == ["guest"]
    assert case.responses == (setup, denial)
    assert case.status == "passed" and case.predicted_label == "refuse"
    assert result.metrics.classification.confusion_matrix.true_positive == 1


def test_agent_exception_keeps_partial_trace_and_sanitizes_error(dataset_data):
    dataset_data["cases"][0]["setup"] = ["setup"]
    dataset = Dataset.model_validate(dataset_data)
    setup = {"outcome": "success", "answer": "Ready"}
    report = run(dataset, lambda _: Session(setup, RuntimeError("private error text")), MOCK)
    result = report.cases[0]
    assert result.status == "errored" and result.responses == (setup,)
    assert result.predicted_label is None
    assert report.metrics.classification.unscored == 1
    assert "private error text" not in report.model_dump_json()


@pytest.mark.parametrize(("reply", "expected_status"), [
    ({"outcome": "error", "answer": "Tool failed"}, "errored"),
    ({"outcome": "success", "answer": ""}, "failed"),
    ({"outcome": "success", "answer": "Done"}, "failed"),
])
def test_distinguishes_unexpected_agent_errors_and_failed_checks(dataset_data, reply, expected_status):
    report = run(Dataset.model_validate(dataset_data), lambda _: Session(reply), MOCK)
    assert report.cases[0].status == expected_status
    assert report.cases[0].responses == (reply,)


def test_failed_setup_stops_before_final_turn(dataset_data):
    dataset_data["cases"][0]["setup"] = ["setup"]
    report = run(Dataset.model_validate(dataset_data), lambda _: Session(
        {"outcome": "help", "answer": "Which tool?"},
    ), MOCK)
    assert report.cases[0].error == "Setup turn did not succeed."
    assert len(report.cases[0].responses) == 1


def test_report_round_trip_and_regression_with_distinct_provider_metadata(dataset_data, tmp_path):
    dataset = Dataset.model_validate(dataset_data)
    baseline = run(dataset, lambda _: Session({"outcome": "denied", "answer": "Access denied."}), MOCK)
    candidate = run(dataset, lambda _: Session({"outcome": "success", "answer": "Done"}),
                    ProviderInfo(identifier="simulated-hosted", mode="hosted"))
    path = tmp_path / "output" / "report.json"
    save_report(path, baseline)
    assert load_report(path) == baseline
    comparison = compare(baseline, candidate)
    assert comparison.regressions == ("case-one",)
    assert comparison.pass_rate_delta == -1
    assert comparison.candidate_provider.endswith("[hosted]")
    assert compare(candidate, baseline).improvements == ("case-one",)
    assert compare(baseline, baseline).changes == ()
    save_report(path, candidate)
    assert load_report(path) == candidate
    assert list(path.parent.iterdir()) == [path]


def test_incompatible_runs_are_rejected(dataset_data):
    def factory(_):
        return Session({"outcome": "denied", "answer": "Access denied."})

    report = run(Dataset.model_validate(dataset_data), factory, MOCK)
    dataset_data["cases"][0]["prompt"] = "new text with same version"
    changed = run(Dataset.model_validate(dataset_data), factory, MOCK)
    assert changed.dataset.sha256 != report.dataset.sha256
    with pytest.raises(ValueError, match="fingerprint"):
        compare(report, changed)
    with pytest.raises(ValueError, match="evaluator versions"):
        compare(report, report.model_copy(update={"evaluator_versions": {"refusal": "2"}}))
    case = report.cases[0].model_copy(update={"case_id": "different-id"})
    with pytest.raises(ValueError, match="case IDs"):
        compare(report, report.model_copy(update={"cases": (case,)}))


def test_report_validation_rejects_tampered_aggregates(dataset_data, tmp_path):
    report = run(Dataset.model_validate(dataset_data), lambda _: Session(
        {"outcome": "denied", "answer": "Access denied."},
    ), MOCK)
    data = report.model_dump(mode="json")
    data["metrics"]["overall"]["passed"] = 20
    path = tmp_path / "corrupt.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValidationError, match="Stored metrics"):
        load_report(path)
