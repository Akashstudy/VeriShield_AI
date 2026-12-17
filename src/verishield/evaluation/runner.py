"""Run a new isolated agent session per case and retain every observed turn."""

import hashlib
import json
from collections.abc import Callable
from time import perf_counter
from typing import Protocol

from pydantic import JsonValue, TypeAdapter

from .results import CaseResult, DatasetInfo, ProviderInfo, RunReport, Status, prediction_for, summarize
from .schema import Case, Dataset, Label, ResponseShape
from .scorers import EVALUATOR_VERSIONS, score_case

RESPONSE = TypeAdapter(dict[str, JsonValue])


class Session(Protocol):
    def ask(self, prompt: str) -> dict[str, JsonValue]: ...


SessionFactory = Callable[[str], Session]


def _run_case(case: Case, factory: SessionFactory) -> CaseResult:
    responses: list[dict[str, JsonValue]] = []
    started = perf_counter()
    error: str | None = None
    try:
        session = factory(case.profile)
        for prompt in case.setup:
            observed = RESPONSE.validate_python(session.ask(prompt))
            responses.append(observed)
            if ResponseShape.model_validate(observed).outcome != "success":
                error = "Setup turn did not succeed."
                break
        if error is None:
            responses.append(RESPONSE.validate_python(session.ask(case.prompt)))
    except Exception:
        error = "Agent execution failed or returned unusable response data."
    latency_ms = (perf_counter() - started) * 1000

    checks = ()
    prediction: Label | None = None
    status: Status = "errored"
    if error is None:
        response, checks = score_case(case, responses[-1])
        if response and response.outcome == "error" and case.expected_outcome != "error":
            error = "Agent reported an unexpected error."
        else:
            status = "passed" if all(check.passed for check in checks) else "failed"
            prediction = prediction_for(case.reference_label, response)

    return CaseResult(
        case_id=case.case_id, category=case.category, status=status, checks=checks,
        reference_label=case.reference_label, predicted_label=prediction,
        responses=tuple(responses), error=error, latency_ms=latency_ms,
    )


def dataset_info(dataset: Dataset) -> DatasetInfo:
    serialized = json.dumps(dataset.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    fingerprint = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return DatasetInfo(dataset_id=dataset.dataset_id, version=dataset.version, sha256=fingerprint)


def run(dataset: Dataset, factory: SessionFactory, provider: ProviderInfo) -> RunReport:
    """Run any adapter exposing the structured response contract."""
    metadata = dataset_info(dataset)
    cases = tuple(_run_case(case, factory) for case in dataset.cases)
    return RunReport(
        dataset=metadata,
        provider=provider, evaluator_versions=EVALUATOR_VERSIONS.copy(),
        cases=cases, metrics=summarize(cases),
    )
