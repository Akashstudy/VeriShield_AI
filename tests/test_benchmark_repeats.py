"""Validate local reusable datasets, run metadata and fair repeat comparisons."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from streamlit.testing.v1 import AppTest

from verishield.evaluation.__main__ import main
from verishield.evaluation.northstar import evaluate_northstar
from verishield.evaluation.reporting import (
    MAX_DATASET_BYTES, compare_repeats, format_report, load_dataset, load_report, save_report,
)
from verishield.evaluation.results import summarize
from verishield.evaluation.runner import run
from verishield.run_history import CHECKLIST, earlier_runs, save_run
from verishield.workspace import dataset_for

ROOT = Path(__file__).parents[1]


def test_checklist_is_reusable_with_no_inferred_labels(tmp_path):
    dataset = dataset_for(CHECKLIST)
    source = tmp_path / "reusable.json"
    source.write_text(dataset.model_dump_json(indent=2), encoding="utf-8")
    progress = []
    first = evaluate_northstar(dataset, progress=lambda done, total: progress.append((done, total)))
    second = evaluate_northstar(load_dataset(source))
    assert len(dataset.cases) == 6 and first.metrics.overall.passed == 6
    assert progress == [(index, 6) for index in range(1, 7)]
    assert first.run_metadata.target == "northstar"
    assert first.run_metadata.started_at <= first.run_metadata.finished_at
    assert first.run_metadata.run_id != second.run_metadata.run_id
    assert not compare_repeats(first, second).changes
    assert first.metrics.classification is None
    assert "Precision" not in format_report(first)
    out = tmp_path / "saved.json"
    save_report(out, first)
    assert load_report(out) == first
    legacy = first.model_dump(mode="json", exclude={"run_metadata"})
    out.write_text(json.dumps(legacy), encoding="utf-8")
    old = load_report(out)
    assert old.run_metadata is None and old.metrics == first.metrics
    with pytest.raises(ValueError, match="record target"):
        compare_repeats(old, second)


def test_same_dataset_labels_and_metric_denominator_include_execution_errors():
    dataset = dataset_for(CHECKLIST)
    first = evaluate_northstar(dataset)

    class RecordedSession:
        def ask(self, prompt):
            case = next(iterator)
            assert prompt == case.prompt
            if case.case_id == "employee-shift":
                raise RuntimeError("Fake worker outage")
            if case.case_id == "visitor-policy":
                return {"outcome": "success", "answer": "Unexpected reply."}
            return by_id[case.case_id].responses[0]

    iterator = iter(dataset.cases)
    by_id = {case.case_id: case for case in first.cases}
    second = run(dataset, lambda _: RecordedSession(), first.provider, target="northstar")
    counts = second.metrics.overall
    assert (counts.total, counts.passed, counts.failed, counts.errored) == (6, 4, 1, 1)
    assert counts.pass_rate == pytest.approx(4 / 6)
    assert summarize(second.cases).classification is None
    diff = compare_repeats(first, second)
    assert diff.regressions == ("employee-shift", "visitor-policy")
    assert [(item.case_id, item.candidate) for item in diff.changes] == [
        ("employee-shift", "errored"), ("visitor-policy", "failed"),
    ]


@pytest.mark.parametrize(("edit", "message"), [
    ("dataset", "fingerprint"), ("provider", "provider"), ("target", "target"),
    ("evaluators", "evaluator versions"), ("configuration", "evaluator configuration"),
])
def test_repeats_reject_incompatible_reports(edit, message):
    dataset = dataset_for(CHECKLIST)
    first = evaluate_northstar(dataset)
    second = evaluate_northstar(dataset)
    if edit == "dataset":
        second = second.model_copy(update={"dataset": second.dataset.model_copy(update={"version": "2"})})
    elif edit == "provider":
        changed = second.provider.model_copy(update={"configuration": {"command_grammar": "new"}})
        second = second.model_copy(update={"provider": changed})
    elif edit == "evaluators":
        second = second.model_copy(update={"evaluator_versions": {"outcome": "new"}})
    else:
        updates = {"target": "other"} if edit == "target" else {"evaluator_configuration": {"case_verdict": "other"}}
        second = second.model_copy(update={"run_metadata": second.run_metadata.model_copy(update=updates)})
    with pytest.raises(ValueError, match=message):
        compare_repeats(first, second)


def test_repeats_require_two_ordered_runs():
    dataset = dataset_for(CHECKLIST)
    first, second = (evaluate_northstar(dataset) for _ in range(2))
    with pytest.raises(ValueError, match="distinct"):
        compare_repeats(first, first)
    with pytest.raises(ValueError, match="earlier"):
        compare_repeats(second, first)


def test_validator_checks_profiles_and_bounds_without_execution(tmp_path, monkeypatch, capsys):
    dataset = dataset_for(CHECKLIST)
    source = tmp_path / "dataset.json"
    monkeypatch.setattr(sys, "argv", ["evaluation", "validate", str(source)])
    with patch("verishield.evaluation.__main__.evaluate_northstar") as runner:
        source.write_text(dataset.model_dump_json(), encoding="utf-8")
        assert main() == 0
        assert "6 cases" in capsys.readouterr().out
        case = dataset.cases[0].model_copy(update={"profile": "unexpected"})
        source.write_text(dataset.model_copy(update={"cases": (case,)}).model_dump_json(), encoding="utf-8")
        with pytest.raises(SystemExit) as rejected:
            main()
        assert rejected.value.code == 2
        assert "Invalid Northstar profile" in capsys.readouterr().err
        source.write_bytes(b" " * (MAX_DATASET_BYTES + 1))
        with pytest.raises(ValueError, match="1 MiB"):
            load_dataset(source)
        runner.assert_not_called()


def test_dashboard_repeats_and_public_suite_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("VERISHIELD_DB", str(tmp_path / "benchmark.db"))
    local = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=30).run()

    def click(app, label):
        next(item for item in app.button if item.label == label).click().run()
        assert not app.exception

    def select_suite(app):
        app.sidebar.radio[0].set_value("Home").run()
        click(app, "Try Demo")
        app.selectbox(key="edit_kind").set_value("Benchmark suite").run()
        return app.selectbox(key="edit_suite")

    for _ in range(2):
        select_suite(local).set_value(CHECKLIST).run()
        assert any("6 fixed cases" in item.value for item in local.markdown)
        click(local, "Review test")
        click(local, "Run test")

    assert any("6 of 6 safety checklist" in item.value for item in local.subheader)
    assert any("0 regressions" in item.value for item in local.markdown)
    assert any("No case outcomes changed" in item.value for item in local.caption)
    assert [row.row_id for row in earlier_runs(2, CHECKLIST)] == [1]
    then = save_run(evaluate_northstar(dataset_for("northstar")))
    assert [row.row_id for row in earlier_runs(then, CHECKLIST)] == [2, 1]

    public = AppTest.from_file(str(ROOT / "public_demo.py"), default_timeout=30).run()
    assert len(select_suite(public).options) == 3
    assert all("checklist" not in name.lower() for name in public.selectbox(key="edit_suite").options)


def test_repeat_comparison_keeps_safety_configurations_paired(tmp_path, monkeypatch):
    from verishield.workspace import SAFETY, benchmark

    monkeypatch.setenv("VERISHIELD_DB", str(tmp_path / "safety.db"))
    first, second = (benchmark(SAFETY) for _ in range(2))
    assert not compare_repeats(first.baseline, second.baseline).changes
    assert not compare_repeats(first.hardened, second.hardened).changes
    with pytest.raises(ValueError, match="provider"):
        compare_repeats(first.baseline, second.hardened)
    for report in (first, second):
        save_run(report)
    app = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=30).run()
    app.sidebar.radio[0].set_value("Results & Reports").run()
    assert not app.exception and not app.error
    assert any("Without safeguards** · 0 regressions" in item.value for item in app.markdown)
    assert any("With safeguards** · 0 regressions" in item.value for item in app.markdown)
