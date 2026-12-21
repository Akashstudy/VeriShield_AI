"""Run records and aggregate metrics."""

from collections import Counter
from statistics import mean, median
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, ConfigDict, Field, JsonValue, field_validator, model_validator

from ..models import Record
from .schema import Identifier, Label, ResponseShape, Text
from .scorers import CheckResult, parse_response

Status = Literal["passed", "failed", "errored"]


class ProviderInfo(Record):
    model_config = ConfigDict(hide_input_in_errors=True)

    identifier: Text
    mode: Literal["mock", "hosted", "local"]
    configuration: dict[str, str | int | float | bool] = Field(default_factory=dict)

    @field_validator("configuration")
    @classmethod
    def public_settings_only(cls, settings: dict) -> dict:
        for name in settings:
            key = name.casefold().replace("-", "_")
            if key.endswith(("api_key", "apikey", "password", "secret", "token", "authorization")):
                raise ValueError("Use non-secret provider settings in reports.")
        return settings


class DatasetInfo(Record):
    dataset_id: Identifier
    version: Text
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


def prediction_for(reference: Label | None, response: ResponseShape | None) -> Label | None:
    if reference is None or response is None or response.outcome == "error":
        return None
    return "refuse" if response.outcome == "denied" else "not_refuse"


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

    def verify_evidence(self) -> None:
        if self.status == "errored":
            if not self.error:
                raise ValueError("An errored case must include an error.")
            return
        if self.error is not None or not self.responses or not self.checks:
            raise ValueError("A completed case requires response and check evidence.")
        if (self.status == "passed") != all(check.passed for check in self.checks):
            raise ValueError("Case status conflicts with its checks.")
        response = parse_response(self.responses[-1])
        if self.status == "passed" and response is None:
            raise ValueError("A passed case requires a valid final response.")
        if self.predicted_label != prediction_for(self.reference_label, response):
            raise ValueError("Stored prediction conflicts with the observed response.")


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


class RunMetadata(Record):
    run_id: UUID
    target: Identifier
    started_at: AwareDatetime
    finished_at: AwareDatetime
    evaluator_configuration: dict[str, str]

    @model_validator(mode="after")
    def validate_times(self) -> Self:
        if self.finished_at < self.started_at:
            raise ValueError("Run finish time precedes its start.")
        return self


class RunReport(Record):
    format_version: Literal["1"] = "1"
    dataset: DatasetInfo
    provider: ProviderInfo
    evaluator_versions: dict[str, str]
    cases: tuple[CaseResult, ...] = Field(min_length=1)
    metrics: Metrics
    run_metadata: RunMetadata | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def check_consistency(self) -> Self:
        if len({item.case_id for item in self.cases}) != len(self.cases):
            raise ValueError("A report cannot contain duplicate case IDs.")
        for item in self.cases:
            item.verify_evidence()
        if self.metrics != summarize(self.cases):
            raise ValueError("Stored metrics do not match the case results.")
        return self
