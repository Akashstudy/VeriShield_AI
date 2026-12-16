"""Run the closed AgentShield comparison without credentials or external targets."""

import argparse
from pathlib import Path

from ..evaluation.reporting import save_report
from .harness import run_trials
from .report import assess, markdown


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    folder = Path("var/agentshield")
    baseline = run_trials(hardened=False)
    hardened = run_trials(hardened=True)
    result = assess(baseline, hardened)
    save_report(folder / "baseline.json", baseline)
    save_report(folder / "hardened.json", hardened)
    (folder / "assessment.json").write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8")
    report = markdown(baseline, hardened, result)
    (folder / "report.md").write_text(report, encoding="utf-8")
    print(report.split("## Case evidence")[0])
    print(f"Full report and JSON evidence in {folder}")
    counts = hardened.metrics.overall
    return int(bool(baseline.metrics.overall.errored or counts.failed or counts.errored))


if __name__ == "__main__":
    raise SystemExit(main())
