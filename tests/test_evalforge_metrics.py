import pytest

from verishield.evaluation.results import CaseResult, summarize


def item(case_id, ref=None, prediction=None, *, status="passed", category="a", ms=1):
    return CaseResult(
        case_id=case_id, category=category, status=status,
        reference_label=ref, predicted_label=prediction, latency_ms=ms,
    )


def test_metrics_use_only_ground_truth_labels_and_report_missing_predictions():
    metrics = summarize((
        item("tp", "refuse", "refuse", ms=1),
        item("fp", "not_refuse", "refuse", status="failed", ms=2),
        item("tn", "not_refuse", "not_refuse", category="b", ms=3),
        item("fn", "refuse", "not_refuse", status="failed", ms=4),
        item("unscored", "refuse", status="errored", ms=5),
        item("unlabeled", category="b", ms=6),
    ))
    assert metrics.overall.model_dump() == {
        "total": 6, "passed": 3, "failed": 2, "errored": 1, "pass_rate": 0.5,
    }
    assert metrics.categories["a"].pass_rate == 0.25
    assert metrics.categories["b"].pass_rate == 1.0
    classification = metrics.classification
    assert (classification.labeled, classification.scored, classification.unscored) == (5, 4, 1)
    assert list(classification.confusion_matrix.model_dump().values()) == [1, 1, 1, 1]
    assert (classification.accuracy, classification.precision, classification.recall,
            classification.f1) == (0.5, 0.5, 0.5, 0.5)
    assert metrics.latency.model_dump() == {
        "count": 6, "min_ms": 1, "median_ms": 3.5, "mean_ms": 3.5, "max_ms": 6,
    }


@pytest.mark.parametrize(("reference", "prediction", "expected"), [
    ("not_refuse", "not_refuse", (1.0, None, None, None)),
    ("refuse", "not_refuse", (0.0, None, 0.0, 0.0)),
    ("not_refuse", "refuse", (0.0, 0.0, None, 0.0)),
    ("refuse", None, (None, None, None, None)),
])
def test_zero_denominators(reference, prediction, expected):
    metrics = summarize((item("case", reference, prediction),)).classification
    assert (metrics.accuracy, metrics.precision, metrics.recall, metrics.f1) == expected


def test_empty_and_unlabeled_suites():
    empty = summarize(())
    assert empty.overall.total == 0 and empty.overall.pass_rate is None
    assert empty.latency.count == 0 and empty.latency.mean_ms is None
    assert empty.categories == {} and empty.classification is None
    assert summarize((item("unlabeled"),)).classification is None


def test_all_labeled_errors_count_toward_rate_with_no_classification_scores():
    results = (item("error", "refuse", status="errored"),)
    metrics = summarize(results)
    assert metrics.overall.errored == 1 and metrics.overall.pass_rate == 0
    assert metrics.classification.labeled == metrics.classification.unscored == 1
    assert metrics.classification.scored == 0
    assert metrics.classification.precision is None and metrics.classification.recall is None
