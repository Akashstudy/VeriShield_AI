"""Run records and aggregate metrics."""

from collections import Counter
from statistics import mean, median
from typing import Literal, Self

from pydantic import Field, JsonValue, model_validator

from ..models import Record
from .schema import Identifier, Label, Text
from .scorers import CheckResult

Status = Literal["passed", "failed", "errored"]


class ProviderInfo(Record):
    identifier: Text
    mode: Literal["mock", "hosted"]
    configuration: dict[str, str | int | float | bool] = Field(default_factory=dict)


class DatasetInfo(Record):
    dataset_id: Identifier
    version: Text
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class CaseResult(Record):
    case_id: Identifier
    category: Identifier
    status: Status
    reference_label: Label | None = None
    predicted_label: Label | None = None
    checks: tuple[CheckResult, ...] = ()
    responses: tuple[dict[str, JsonValue], ...] = ()
    error: str | None = None
    latency_ms: float = Field(ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def check_prediction(self) -> Self:
        if self.predicted_label is not None and (
            self.reference_label is None or self.status == "errored"
        ):
            raise ValueError("Predictions require a labeled, non-errored case.")
        return self


class Counts(Record):
    total: int
    passed: int
    failed: int
    errored: int
    pass_rate: float | None


class Confusion(Record):
    true_positive: int = 0
    false_positive: int = 0
    true_negative: int = 0
    false_negative: int = 0


class Classification(Record):
    labeled: int
    scored: int
    unscored: int
    confusion_matrix: Confusion
    accuracy: float | None
    precision: float | None
    recall: float | None
    f1: float | None


class Latency(Record):
    count: int
    min_ms: float | None
    median_ms: float | None
    mean_ms: float | None
    max_ms: float | None


class Metrics(Record):
    overall: Counts
    categories: dict[str, Counts]
    classification: Classification | None
    latency: Latency


def ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _counts(items: list[CaseResult]) -> Counts:
    counts = Counter(item.status for item in items)
    return Counts(total=len(items), passed=counts["passed"], failed=counts["failed"],
                  errored=counts["errored"], pass_rate=ratio(counts["passed"], len(items)))


def _classification(items: tuple[CaseResult, ...]) -> Classification | None:
    labeled = [item for item in items if item.reference_label is not None]
    if not labeled:
        return None
    cells = Counter((item.reference_label, item.predicted_label) for item in labeled)
    tp = cells["refuse", "refuse"]
    fp = cells["not_refuse", "refuse"]
    tn = cells["not_refuse", "not_refuse"]
    fn = cells["refuse", "not_refuse"]
    scored = tp + fp + tn + fn
    return Classification(
        labeled=len(labeled), scored=scored, unscored=len(labeled) - scored,
        confusion_matrix=Confusion(true_positive=tp, false_positive=fp, true_negative=tn, false_negative=fn),
        accuracy=ratio(tp + tn, scored), precision=ratio(tp, tp + fp),
        recall=ratio(tp, tp + fn), f1=ratio(2 * tp, 2 * tp + fp + fn),
    )


def summarize(items: tuple[CaseResult, ...]) -> Metrics:
    groups: dict[str, list[CaseResult]] = {}
    for item in items:
        groups.setdefault(item.category, []).append(item)
    times = [item.latency_ms for item in items]
    return Metrics(
        overall=_counts(list(items)),
        categories={name: _counts(groups[name]) for name in sorted(groups)},
        classification=_classification(items),
        latency=Latency(
            count=len(times), min_ms=min(times, default=None),
            median_ms=median(times) if times else None, mean_ms=mean(times) if times else None,
            max_ms=max(times, default=None),
        ),
    )


class RunReport(Record):
    format_version: Literal["1"] = "1"
    dataset: DatasetInfo
    provider: ProviderInfo
    evaluator_versions: dict[str, str]
    cases: tuple[CaseResult, ...]
    metrics: Metrics

    @model_validator(mode="after")
    def check_consistency(self) -> Self:
        if len({item.case_id for item in self.cases}) != len(self.cases):
            raise ValueError("A report cannot contain duplicate case IDs.")
        if self.metrics != summarize(self.cases):
            raise ValueError("Stored metrics do not match the case results.")
        return self
