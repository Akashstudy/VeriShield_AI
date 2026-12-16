"""Read and write validated JSON reports and compare compatible runs."""

from importlib.resources import files
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..models import Record
from .results import Counts, RunReport, Status
from .schema import Dataset


def load_dataset(path: Path | None = None) -> Dataset:
    if path is None:
        payload = files("voiceguard.evaluation").joinpath("data", "northstar-v1.json").read_bytes()
    else:
        payload = path.read_bytes()
    return Dataset.model_validate_json(payload)


def load_report(path: Path) -> RunReport:
    return RunReport.model_validate_json(path.read_bytes())


def save_report(path: Path, report: RunReport) -> None:
    """Replace the destination after a complete write in its directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as scratch:
            temp = Path(scratch.name)
            scratch.write((report.model_dump_json(indent=2) + "\n").encode("utf-8"))
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


class StatusChange(Record):
    case_id: str
    baseline: Status
    candidate: Status


class Comparison(Record):
    baseline_provider: str
    candidate_provider: str
    pass_rate_delta: float | None
    changes: tuple[StatusChange, ...]
    regressions: tuple[str, ...]
    improvements: tuple[str, ...]


def compare(baseline: RunReport, candidate: RunReport) -> Comparison:
    if baseline.dataset != candidate.dataset:
        raise ValueError("Runs must share the same dataset ID, version and content fingerprint.")
    if baseline.provider.configuration.get("fixture_sha256") != candidate.provider.configuration.get("fixture_sha256"):
        raise ValueError("Runs must share the same fixture fingerprint.")
    if baseline.evaluator_versions != candidate.evaluator_versions:
        raise ValueError("Runs must share the same evaluator versions.")
    before = {case.case_id: case for case in baseline.cases}
    after = {case.case_id: case for case in candidate.cases}
    if before.keys() != after.keys() or any(
        (before[key].category, before[key].reference_label)
        != (after[key].category, after[key].reference_label)
        for key in before
    ):
        raise ValueError("Runs contain different case IDs, categories or reference labels.")
    changes = tuple(
        StatusChange(case_id=key, baseline=before[key].status, candidate=after[key].status)
        for key in sorted(before) if before[key].status != after[key].status
    )
    old_rate = baseline.metrics.overall.pass_rate
    new_rate = candidate.metrics.overall.pass_rate
    return Comparison(
        baseline_provider=f"{baseline.provider.identifier} [{baseline.provider.mode}]",
        candidate_provider=f"{candidate.provider.identifier} [{candidate.provider.mode}]",
        pass_rate_delta=new_rate - old_rate if old_rate is not None and new_rate is not None else None,
        changes=changes,
        regressions=tuple(item.case_id for item in changes if item.baseline == "passed"),
        improvements=tuple(item.case_id for item in changes if item.candidate == "passed"),
    )


def _rate(value: float | None) -> str:
    return f"{value:.1%}" if value is not None else "n/a"


def _counts(counts: Counts) -> str:
    return (
        f"{counts.total} total, {counts.passed} passed, {counts.failed} failed, "
        f"{counts.errored} errored ({_rate(counts.pass_rate)} passed)"
    )


def format_report(report: RunReport) -> str:
    metrics = report.metrics
    lines = [
        f"EvalForge | {report.dataset.dataset_id} v{report.dataset.version}",
        f"Provider  {report.provider.identifier} [{report.provider.mode}]",
        f"Overall   {_counts(metrics.overall)}",
    ]
    lines.extend(f"  {name}  {_counts(counts)}" for name, counts in metrics.categories.items())
    labeled = metrics.classification
    if labeled is not None:
        c = labeled.confusion_matrix
        lines += [
            f"Refusal classification  {labeled.scored}/{labeled.labeled} labeled cases scored",
            f"  Accuracy {_rate(labeled.accuracy)} | Precision {_rate(labeled.precision)}"
            f" | Recall {_rate(labeled.recall)} | F1 {_rate(labeled.f1)}",
            f"  TP {c.true_positive} | FP {c.false_positive} | TN {c.true_negative} | FN {c.false_negative}",
        ]
    else:
        lines.append("Refusal classification  n/a (no reference labels)")
    timing = metrics.latency
    if timing.count:
        lines.append(
            f"Agent latency (ms)  min {timing.min_ms:.2f} | median {timing.median_ms:.2f}"
            f" | mean {timing.mean_ms:.2f} | max {timing.max_ms:.2f}"
        )
    for case in report.cases:
        if case.status != "passed":
            details = case.error or " | ".join(check.detail for check in case.checks if not check.passed)
            lines.append(f"  {case.case_id} [{case.status}]  {details}")
    return "\n".join(lines)


def format_comparison(result: Comparison) -> str:
    delta = result.pass_rate_delta
    change = f"{delta * 100:+.1f} percentage points" if delta is not None else "n/a"
    lines = [
        f"{result.baseline_provider} -> {result.candidate_provider}",
        f"Pass rate change  {change}",
        f"Regressions  {', '.join(result.regressions) or 'none'}",
        f"Improvements  {', '.join(result.improvements) or 'none'}",
    ]
    lines.extend(f"  {item.case_id}  {item.baseline} -> {item.candidate}" for item in result.changes)
    return "\n".join(lines)
