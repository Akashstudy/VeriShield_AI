"""Run and persist one local benchmark."""

from .evalforge import run_suite
from .storage import save_report


def main() -> int:
    report = run_suite()
    save_report(report)
    for result in report.results:
        print(result.case_id, result.response.decision, result.response.answer)
    print(f"{report.passed}/{len(report.results)} passed")
    return int(report.passed != len(report.results))


if __name__ == "__main__":
    raise SystemExit(main())
