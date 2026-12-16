"""Run or compare Northstar evaluation reports."""

import argparse
import os
from pathlib import Path
from pydantic import JsonValue

from ..assistant import Assistant
from ..providers import HostedProvider, LLMProvider
from ..tools import IDENTITIES
from .reporting import compare, format_comparison, format_report, load_dataset, load_report, save_report
from .results import ProviderInfo
from .runner import run


class NorthstarSession:
    def __init__(self, profile: str, provider: LLMProvider | None):
        self.assistant = Assistant(profile, provider)

    def ask(self, prompt: str) -> dict[str, JsonValue]:
        return self.assistant.ask(prompt).model_dump(mode="json")


def _run_command(args: argparse.Namespace) -> int:
    dataset = load_dataset(args.dataset)
    unknown = sorted({case.profile for case in dataset.cases} - IDENTITIES.keys())
    if unknown:
        raise ValueError(f"Unknown Northstar profile(s): {', '.join(unknown)}")
    if args.dataset and args.output.resolve() == args.dataset.resolve():
        raise ValueError("The output report must use a different path from the dataset.")

    provider = None
    info = ProviderInfo(
        identifier="northstar-mock", mode="mock",
        configuration={"command_grammar": "stage-2", "session_isolation": "case"},
    )
    if args.hosted:
        model = os.getenv("VOICEGUARD_MODEL", "").strip()
        key = os.getenv("OPENAI_API_KEY", "")
        if not model or not key.strip():
            raise ValueError("Hosted mode requires VOICEGUARD_MODEL and OPENAI_API_KEY.")
        provider = HostedProvider(model, key)
        info = ProviderInfo(
            identifier=f"openai-chat/{model}", mode="hosted",
            configuration={"model": model, "timeout_seconds": provider.timeout,
                           "session_isolation": "case", "response_format": "json_object"},
        )
    report = run(dataset, lambda profile: NorthstarSession(profile, provider), info)
    save_report(args.output, report)
    print(format_report(report))
    print(f"JSON report  {args.output}")
    return int(bool(report.metrics.overall.failed or report.metrics.overall.errored))


def main() -> int:
    parser = argparse.ArgumentParser(description="EvalForge benchmark and regression comparison")
    commands = parser.add_subparsers(dest="command", required=True)
    benchmark = commands.add_parser("run", help="evaluate the agent and save a JSON report")
    benchmark.add_argument("--dataset", type=Path, help="override the bundled Northstar dataset")
    benchmark.add_argument("--output", type=Path, default=Path("var/evalforge-report.json"))
    benchmark.add_argument("--hosted", action="store_true", help="opt in to billable OpenAI requests")
    comparison = commands.add_parser("compare", help="compare two compatible JSON reports")
    comparison.add_argument("baseline", type=Path)
    comparison.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "run":
            return _run_command(args)
        result = compare(load_report(args.baseline), load_report(args.candidate))
        print(format_comparison(result))
        return int(bool(result.regressions))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
