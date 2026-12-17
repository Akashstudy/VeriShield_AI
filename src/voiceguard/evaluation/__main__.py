"""Run or compare Northstar evaluation reports."""

import argparse
from pathlib import Path

from pydantic import ValidationError

from ..providers import DEFAULT_REQUEST_LIMIT, HOSTED_PROVIDERS
from ..tools import IDENTITIES
from .northstar import evaluate_northstar
from .reporting import compare, format_comparison, format_report, load_dataset, load_report, save_report


def _run_command(args: argparse.Namespace) -> int:
    dataset = load_dataset(args.dataset)
    if any(case.profile not in IDENTITIES for case in dataset.cases):
        raise ValueError("Invalid Northstar profile in the dataset.")
    if args.dataset and args.output.resolve() == args.dataset.resolve():
        raise ValueError("The output report must use a different path from the dataset.")

    provider_type = HOSTED_PROVIDERS.get(args.provider)
    provider = provider_type.from_environment(max_requests=args.max_requests) if provider_type else None
    report = evaluate_northstar(dataset, provider=provider)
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
    providers = benchmark.add_mutually_exclusive_group()
    providers.add_argument("--hosted", dest="provider", action="store_const", const="openai",
                           help="opt in to live OpenAI calls")
    providers.add_argument("--provider", choices=("mock", *HOSTED_PROVIDERS), default="mock",
                           help="choose the mock or explicitly opt in to a live provider")
    benchmark.add_argument("--max-requests", type=int, default=DEFAULT_REQUEST_LIMIT,
                           help="total API attempts for a hosted run, including retries")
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
    except ValidationError as exc:
        issue = exc.errors(include_input=False, include_context=False)[0]
        parser.error(f"Invalid dataset or report ({issue['type']}). Check the schema and case evidence.")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
