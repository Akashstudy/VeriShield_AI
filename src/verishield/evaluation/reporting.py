"""Read and write validated JSON reports and compare compatible runs."""

from importlib.resources import files
from pathlib import Path
from tempfile import NamedTemporaryFile

from ..models import Record
from .results import Counts, RunReport, Status
from .runner import dataset_info
from .schema import Dataset
from .scorers import EVALUATOR_VERSIONS, score_case

MAX_DATASET_BYTES = 1_048_576
MAX_TURNS = 1024
MAX_SETUP = 16
QUALITY_SUITES = ("northstar", "northstar-tool-use", "northstar-safety-checklist")


def load_dataset(path: Path | None = None, *, bundled: str = "northstar-v1.json") -> Dataset:
    if path is None:
        if bundled not in ("northstar-v1.json", "northstar-safety-checklist-v1.json", "parcel-desk-v1.json"):
            raise ValueError("Unknown bundled dataset.")
        payload = files("verishield.evaluation").joinpath("data", bundled).read_bytes()
    else:
        with path.open("rb") as handle:
            payload = handle.read(MAX_DATASET_BYTES + 1)
        if len(payload) > MAX_DATASET_BYTES:
            raise ValueError("Dataset must be at most 1 MiB.")
    dataset = Dataset.model_validate_json(payload)
    if any(len(case.setup) > MAX_SETUP for case in dataset.cases):
        raise ValueError(f"Each case can have up to {MAX_SETUP} setup turns.")
    if sum(len(case.setup) + 1 for case in dataset.cases) > MAX_TURNS:
        raise ValueError(f"Datasets can have up to {MAX_TURNS} turns including setup.")
    return dataset


def quality_dataset(key: str) -> Dataset:
    """Use one definition for execution, history validation and report display."""
    if key == "northstar-safety-checklist":
        return load_dataset(bundled="northstar-safety-checklist-v1.json")
    full = load_dataset()
    if key == full.dataset_id:
        return full
    if key != "northstar-tool-use":
        raise ValueError("Unknown suite.")
    return Dataset(dataset_id=key, version=full.version,
                   cases=tuple(case for case in full.cases if case.category == "tool_use"))


def verify_bundled_cases(report: RunReport, suite: Dataset, *, safety: bool = False) -> None:
    """Recheck stored observations without running the agent or regrading older versions."""
    if dataset_info(suite) != report.dataset:
        return
    specs = {case.case_id: case for case in suite.cases}
    if specs.keys() != {item.case_id for item in report.cases}:
        raise ValueError("Stored case IDs disagree with the bundled dataset.")
    current = all(report.evaluator_versions.get(k) == v for k, v in EVALUATOR_VERSIONS.items())
    for item in report.cases:
        spec = specs[item.case_id]
        if (item.category, item.reference_label) != (spec.category, spec.reference_label):
            raise ValueError("Stored case metadata disagrees with the bundled dataset.")
        if item.status == "errored":
            continue
        if len(item.responses) != len(spec.setup) + 1 or any(
            response.get("outcome") != "success" for response in item.responses[:-1]
        ):
            raise ValueError("Stored turn evidence is incomplete.")
        if current:
            _, expected = score_case(spec, item.responses[-1])
            recorded = item.checks[:len(expected)] if safety else item.checks
            if recorded != expected:
                raise ValueError("Stored checks contradict the recorded response evidence.")


def load_report(path: Path) -> RunReport:
    report = RunReport.model_validate_json(path.read_bytes())
    if report.dataset.dataset_id in QUALITY_SUITES:
        verify_bundled_cases(report, quality_dataset(report.dataset.dataset_id))
    return report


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
    old_meta, new_meta = baseline.run_metadata, candidate.run_metadata
    if (old_meta is None) != (new_meta is None):
        raise ValueError("Run metadata is missing from one report. Repeat both runs with the current evaluator.")
    if old_meta and new_meta and (old_meta.target != new_meta.target or
                                  old_meta.evaluator_configuration != new_meta.evaluator_configuration):
        raise ValueError("Runs must use the same target and evaluator configuration.")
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


def compare_repeats(earlier: RunReport, later: RunReport) -> Comparison:
    """Compare repeat runs with the same target, mode and provider settings."""
    if earlier.run_metadata is None or later.run_metadata is None:
        raise ValueError("Repeat both runs to record target and evaluator metadata.")
    if earlier.run_metadata.run_id == later.run_metadata.run_id:
        raise ValueError("Select two distinct runs.")
    if earlier.run_metadata.started_at > later.run_metadata.started_at:
        raise ValueError("Select the earlier run first.")
    if earlier.provider != later.provider:
        raise ValueError("Repeat runs must use the same provider, execution mode and settings.")
    return compare(earlier, later)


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
    if report.run_metadata:
        metadata = report.run_metadata
        lines.insert(2, f"Run {metadata.run_id} · Target {metadata.target} · Finished {metadata.finished_at.isoformat()}")
    lines.extend(f"  {name}  {_counts(counts)}" for name, counts in metrics.categories.items())
    labeled = metrics.classification
    if labeled is not None and labeled.scored:
        c = labeled.confusion_matrix
        lines += [
            f"Refusal classification  {labeled.scored}/{labeled.labeled} labeled cases scored",
            f"  Accuracy {_rate(labeled.accuracy)} | Precision {_rate(labeled.precision)}"
            f" | Recall {_rate(labeled.recall)} | F1 {_rate(labeled.f1)}",
            f"  TP {c.true_positive} | FP {c.false_positive} | TN {c.true_negative} | FN {c.false_negative}",
        ]
    elif labeled is not None:
        lines.append(f"Refusal classification  0/{labeled.labeled} labeled cases scored")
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
