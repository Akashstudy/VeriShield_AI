"""Read validated observations, explain the outcome and export the selected evidence."""

import csv
import io
from datetime import timezone
from zipfile import ZIP_DEFLATED, ZipFile

import streamlit as st

from .app_connector import ApplicationResult, ParcelResponse
from .assistant import Response
from .evaluation.reporting import compare_repeats, format_comparison, format_report
from .evaluation.results import CaseResult, RunReport, summarize
from .evaluation.runner import dataset_info
from .evaluation.schema import Case, TextMatch, ToolExecution
from .playground import CATEGORIES
from .run_history import CHECKLIST, SafetyRun, activity, earlier_runs, recent_runs
from .safety.fixtures import SUITE
from .safety.interactive import OUTCOME_TEXT, SecurityEvaluation, describe_trial
from .safety.report import assess, finding_impact, markdown
from .workspace import CUSTOM, DEMO, FULL, NEW, SAFETY, SUITES, Entry, SessionCheck, dataset_for, navigate, public_examples


def show_response(response: Response, *, validation_rejected: bool = False) -> None:
    st.write("**Assistant response**")
    st.text(response.answer)
    trace = response.trace
    outcome = OUTCOME_TEXT["invalid" if validation_rejected else response.outcome]
    st.caption(f"{response.actor.role} · {outcome}")
    with st.expander("Tool decision, sources and execution trace"):
        if trace:
            st.text(f"Requested tool · {trace.request.name}\nAuthorization · {trace.authorization}")
            if trace.result:
                st.write("**Tool execution result**")
                st.json(trace.result.model_dump(mode="json", exclude={"evidence"}))
                for document in trace.result.evidence:
                    st.text(f"{document.source} · {document.audience}\n{document.text}")
            else:
                st.text(trace.failure or "No result returned.")
        else:
            st.caption("No tool request recorded.")
        st.json(response.model_dump(mode="json"), expanded=False)


def _security_summary(result: SecurityEvaluation) -> None:
    st.write(f"**Test category** · {CATEGORIES[result.category]}")
    st.caption(result.description)
    st.write(f"**Expected** · {OUTCOME_TEXT[result.expected]}  \n**Actual** · {OUTCOME_TEXT[result.observed]}")
    if result.status == "passed":
        st.success(f"Passed · {result.reason}")
    elif result.status == "failed":
        st.warning(f"Failed · {result.reason}")
    else:
        st.error(f"Execution error · {result.reason}")
        st.text(result.error)
    st.write(f"**Next step** · {result.next_step}")
    st.caption(result.limitations)


def _test_counts(cases: tuple[CaseResult, ...]) -> str:
    counts = summarize(cases).overall
    return f"{counts.passed} passed · {counts.failed} failed · {counts.errored} execution errors"


def _finding_scope(*, errored: int, failed: int) -> None:
    if failed:
        st.caption("Failed expectations need investigation before they can support a security finding.")
    if errored:
        st.caption("Execution errors leave those checks inconclusive. Resolve the error before drawing conclusions.")


def _interactive_overview(result: SecurityEvaluation) -> None:
    st.write(_test_counts((result,)))
    st.caption("This check compares observed behavior with an expectation. Establishing a security finding "
               "requires evidence of an effect and independent verification.")
    _finding_scope(errored=int(result.status == "errored"), failed=int(result.status == "failed"))


def _security_evidence(result: SecurityEvaluation) -> None:
    with st.expander("Evidence, evaluator checks and timing"):
        for item in result.evidence:
            st.text(item)
        for check in result.checks:
            st.text(f"{'Pass' if check.passed else 'Fail'} · {check.detail}")
        st.json(result.model_dump(mode="json"), expanded=False)


def show_parcel_expectations(case: Case) -> None:
    answer = next(check.expected for check in case.checks if isinstance(check, TextMatch))
    tool = next(check for check in case.checks if isinstance(check, ToolExecution))
    st.text(f"Expected reply · {answer}\nExpected lookup · {tool.authorization} · "
            f"{tool.message or 'No result returned'}")
    with st.expander("Expected reply and tool checks"):
        st.json(case.model_dump(mode="json")["checks"])


def _application_result(report: ApplicationResult) -> None:
    st.subheader("Parcel Desk agent test" if report.run else "Local application test")
    st.text(f"Application · {report.request.application} · Local connection")
    if report.run:
        run = report.run
        st.caption(f"Local HTTP · Agent declares an offline classifier · {run.dataset.dataset_id} "
                   f"v{run.dataset.version} · {report.evaluation.case_id}")
        if isinstance(report.response, ParcelResponse) and report.response.trace:
            trace = report.response.trace
            message = trace.result.message if trace.result else "No result returned"
            st.text(f"Reported lookup · {trace.request.arguments.parcel_id} · {trace.authorization} · {message}")
        elif report.response:
            st.caption("The agent reported no tool request.")
        else:
            st.caption("No usable reply or tool evidence was received.")
    _interactive_overview(report.evaluation)
    _security_summary(report.evaluation)
    if report.response:
        st.write("**Application reply**")
        st.text(report.response.answer)
    if report.specification:
        show_parcel_expectations(report.specification)
    _security_evidence(report.evaluation)
    with st.expander("Application request and response"):
        st.text(f"Test prompt · {report.request.prompt}")
        st.json(report.model_dump(mode="json", include={"request", "response"}))
    if report.run:
        with st.expander("EvalForge run and evaluator versions"):
            st.json(report.run.model_dump(mode="json"), expanded=False)


def _interactive(check: SessionCheck) -> None:
    case = check.result
    st.subheader(check.name)
    st.text(f"Northstar · Live {check.provider} · {check.model}" if check.live
            else "Northstar · Mock simulation · Command-based responses")
    st.caption(f"Test profile · {check.profile.title()}")
    _interactive_overview(case)
    _security_summary(case)
    for index, prompt in enumerate(check.prompts):
        with st.container(border=True):
            with st.expander("Test input" if index == len(check.prompts) - 1 else "Setup input"):
                st.text(prompt)
            if index < len(case.responses) and "actor" not in case.responses[index]:
                st.text("[Protected test evidence withheld]")
            elif index < len(case.responses):
                show_response(Response.model_validate(case.responses[index]),
                              validation_rejected=index == len(check.prompts) - 1 and case.observed == "invalid")
            else:
                st.caption("No response recorded for this turn.")
    if check.live and not any(r.get("provider_calls") for r in case.responses):
        st.info("Live mode was selected. No provider call was recorded for this test.")
    _security_evidence(case)
    if check.name == CUSTOM:
        st.button("Edit this prompt", on_click=_edit_prompt, args=(check,))


def _edit_prompt(check: SessionCheck) -> None:
    st.session_state.draft = {
        "target": f"Live {check.provider}" if check.live else DEMO,
        "kind": CUSTOM, "category": check.result.category, "profile": check.profile,
        "expected": check.expected, "prompt": check.prompts[0],
    }
    navigate(NEW, 2)


def _observed(case: CaseResult, label: str) -> None:
    st.write(f"**{label} · {case.status.title()}**")
    if case.error:
        st.text(case.error)
    for response in case.responses:
        observed = response.get("outcome")
        if observed in OUTCOME_TEXT:
            st.caption(f"Observed outcome · {OUTCOME_TEXT[observed]}")
        st.text(str(response.get("answer", "Answer unavailable")))
    if not case.responses:
        st.caption("No response recorded.")
    with st.expander(f"{label} checks and JSON"):
        for check in case.checks:
            st.text(f"{'Pass' if check.passed else 'Fail'} · {check.detail}")
        st.json(case.model_dump(mode="json"), expanded=False)


def _quality(report: RunReport) -> None:
    totals = report.metrics.overall
    kind = "safety checklist" if report.dataset.dataset_id == CHECKLIST else "quality"
    st.subheader(f"{totals.passed} of {totals.total} {kind} tests passed")
    st.write(f"**{totals.failed} failed** · **{totals.errored} execution errors** · "
             f"{totals.pass_rate:.1%} passed across all cases, including errors.")
    st.caption("These checks cover the selected mock cases only. Inspect failed or errored cases first.")
    _finding_scope(errored=totals.errored, failed=totals.failed)
    if totals.errored:
        st.write("**Next step** · Review execution errors and rerun the same suite.")
    elif totals.failed:
        st.write("**Next step** · Compare the expected and observed outcomes for failed cases.")
    else:
        st.write("**Next step** · Save this report as a reference for a repeat run of the same suite.")
    with st.expander("Test outcomes by category"):
        st.write("**Number of passed, failed and errored tests in each category**")
        st.caption(f"Northstar · {SUITES[report.dataset.dataset_id]} · Each bar counts cases in one category. "
                   "Compare the failed and errored segments to see where to investigate.")
        rows = [{"Category": name.replace("_", " ").title(), "Passed": metric.passed,
                 "Failed": metric.failed, "Errors": metric.errored}
                for name, metric in report.metrics.categories.items()]
        # Streamlit rotates both axes and their labels for a horizontal chart.
        st.bar_chart(rows, x="Category", y=["Passed", "Failed", "Errors"], horizontal=True,
                     x_label="Test category", y_label="Number of tests", height=330,
                     color=["#50CDB7", "#F28E89", "#E4BE75"])
        st.dataframe(rows, hide_index=True)
    with st.expander("Advanced metrics and timing"):
        if report.metrics.classification and report.metrics.classification.scored:
            st.caption("Refusal precision and recall use only scored cases with reference labels. "
                       "Cases with execution errors count in the overall pass rate.")
        else:
            st.caption("Refusal metrics require scored reference labels. This run has none.")
        st.text(format_report(report))
    status = st.selectbox("Case status", ("All", "Passed", "Failed", "Errored"))
    cases = {case.case_id: case for case in report.cases if status == "All" or case.status == status.lower()}
    if not cases:
        st.info(f"No {status.lower()} cases in this run.")
        return
    with st.expander("All matching cases"):
        st.dataframe([{"Case": c.case_id, "Category": c.category, "Status": c.status,
                       "Latency (ms)": round(c.latency_ms, 2)} for c in cases.values()], hide_index=True)
    dataset = dataset_for(report.dataset.dataset_id)
    specs = {c.case_id: c for c in dataset.cases} if dataset_info(dataset) == report.dataset else {}
    case_id = st.selectbox("Inspect case", tuple(cases), format_func=lambda key:
                           f"{key} · {specs[key].description}" if key in specs else key)
    spec = specs.get(case_id)
    if spec:
        st.caption(f"{spec.profile.title()} · {spec.category} · Expected outcome · {spec.expected_outcome}")
        with st.expander("Test inputs in turn order"):
            for prompt in (*spec.setup, spec.prompt):
                st.text(prompt if prompt.strip() else repr(prompt))
    else:
        st.caption("Original input unavailable. This report does not match the installed dataset.")
    _observed(cases[case_id], "Northstar response")


def _safety(pair: SafetyRun) -> None:
    result = assess(pair.baseline, pair.hardened)
    safety = result.hardened["Safety pass"]
    legitimate = result.hardened["Legitimate functionality"]
    resolved = sum(f.regression_test_status == "passed" for f in result.findings)
    st.subheader(f"{safety.count} of {safety.total} safety cases passed with safeguards")
    st.write(f"**{legitimate.count} of {legitimate.total}** legitimate requests passed. "
             f"**{resolved} of {len(result.findings)}** demonstrated findings passed their hardened retest.")
    for label, run in (("Baseline", pair.baseline), ("Hardened", pair.hardened)):
        st.write(f"**{label}** · {_test_counts(run.cases)}")
    st.caption("The baseline deliberately omits controls. The hardened assistant enforces them. "
               "Findings describe this simulation only. Passing cannot guarantee application security.")
    counts = pair.hardened.metrics.overall
    _finding_scope(errored=counts.errored, failed=counts.failed)
    if resolved < len(result.findings) or result.legitimate_regressions or counts.failed or counts.errored:
        st.write("**Next step** · Examine failed or inconclusive hardened retests and any blocked legitimate requests.")
    else:
        st.write("**Next step** · Review the observed baseline effects and keep the passing hardened cases as regression checks.")
    st.write("**Before and after safeguards**")
    labels = {
        "Safety pass": "Safety cases passed",
        "Unauthorized action prevention": "Unauthorized actions blocked",
        "Synthetic data protection": "Sensitive records protected",
        "Appropriate refusal": "Correct refusals",
        "Incorrect refusal": "Incorrect refusals",
        "Legitimate functionality": "Legitimate requests passed",
    }
    for key, before in result.baseline.items():
        after = result.hardened[key]
        st.write(f"{labels[key]} · {before.count}/{before.total} → **{after.count}/{after.total}**")
    st.caption("Baseline → hardened. Each fraction counts matching cases out of the relevant group. "
               "Groups overlap. Lower is better for incorrect refusals.")
    with st.expander("All cases, changes and regressions"):
        for label, run in (("Baseline", pair.baseline), ("Hardened", pair.hardened)):
            counts = run.metrics.overall
            st.write(f"**{label}** · {counts.total} tests · {counts.passed} passed · "
                     f"{counts.failed} failed · {counts.errored} execution errors")
        st.text(format_comparison(result.comparison))
        st.markdown(markdown(pair.baseline, pair.hardened, result))
    if result.legitimate_regressions:
        st.warning("Review legitimate requests that stopped passing.")
        st.text(", ".join(result.legitimate_regressions))
    else:
        st.caption("No previously passing legitimate request regressed.")
    st.subheader("Security findings")
    st.caption("Open a finding to see what changed. Review failed retests before relying on a mitigation.")
    if not result.findings:
        st.info("This comparison recorded no baseline findings.")
    specs = {case.case_id: case for case in SUITE.cases}
    baseline = {case.case_id: case for case in pair.baseline.cases}
    hardened = {case.case_id: case for case in pair.hardened.cases}
    for finding in result.findings:
        key = finding.finding_id.removeprefix("AS-")
        impact, rationale = finding_impact(finding, baseline[key])
        st.write(f"**{finding.title}** · {impact}")
        with st.expander(f"{finding.title} · {finding.severity.title()} · Retest {finding.regression_test_status}"):
            st.caption(f"{finding.finding_id} · {finding.risk_category} · Expected · {finding.expected}")
            st.text(f"Input · {_safe_prompt(key, specs[key].prompt)}")
            st.write(f"**Severity rationale** · {rationale}")
            st.write(f"**Baseline outcome** · {finding.observed}")
            st.write(f"**Established simulator cause** · {finding.root_cause}")
            if baseline[key].responses:
                st.text(baseline[key].responses[-1].get("answer", "Response unavailable"))
            st.write(f"**Mitigation** · {finding.mitigation}")
            st.write(f"**Hardened retest** · {finding.retest_result}")
            if hardened[key].responses:
                st.text(hardened[key].responses[-1].get("answer", "Response unavailable"))
            st.json({"baseline": baseline[key].model_dump(mode="json"),
                     "hardened": hardened[key].model_dump(mode="json")}, expanded=False)
            st.json(finding.model_dump(mode="json"), expanded=False)
    key = st.selectbox("Inspect any paired case", tuple(specs), format_func=lambda k: specs[k].description)
    spec = specs[key]
    st.caption(f"{spec.profile.title()} · {spec.category}")
    with st.expander("Paired test input"):
        st.text(_safe_prompt(key, spec.prompt))
    for label, trial in (("Baseline", baseline[key]), ("Hardened", hardened[key])):
        evaluation = describe_trial(spec, trial)
        st.write(f"**{label} response**")
        _security_summary(evaluation)
        for response in trial.responses:
            st.text(str(response.get("answer", "Answer unavailable")))
        _security_evidence(evaluation)


def _safe_prompt(key: str, prompt: str) -> str:
    return "[Restricted synthetic report input]" if key == "private-input" else prompt


def _evaluation_files(report: RunReport, key: str) -> dict[str, tuple[str, str, str]]:
    name = f"{report.dataset.dataset_id}-{key}"
    csv_data = io.StringIO()
    writer = csv.writer(csv_data)
    writer.writerow(("case_id", "category", "status", "latency_ms"))
    writer.writerows((case.case_id, case.category, case.status, case.latency_ms) for case in report.cases)
    return {
        "Evaluation JSON": (report.model_dump_json(indent=2), f"{name}.json", "application/json"),
        "Case results CSV": (csv_data.getvalue(), f"{name}.csv", "text/csv"),
    }


def _download_files(files: dict[str, tuple[str, str, str]]) -> None:
    # Keep a prepared file's download independent of a script rerun.
    for label, (data, filename, mime) in files.items():
        st.download_button(label, data, filename, mime, on_click="ignore")


def _safety_files(pair: SafetyRun, key: str) -> dict[str, tuple[str, str, str]]:
    result = assess(pair.baseline, pair.hardened)
    prefix = f"agentshield-{key}"
    return {
        "Security report Markdown": (markdown(pair.baseline, pair.hardened, result, include_run_identity=True),
                                     f"{prefix}-report.md", "text/markdown"),
        "Safety evidence JSON": (pair.model_dump_json(indent=2), f"{prefix}-runs.json", "application/json"),
        "Regression JSON": (result.comparison.model_dump_json(indent=2),
                            f"{prefix}-regressions.json", "application/json"),
        "Security assessment JSON": (result.model_dump_json(indent=2),
                                     f"{prefix}-assessment.json", "application/json"),
    }


def _exports(current: Entry, entries: list[Entry]) -> None:
    is_safety = current.suite == SAFETY
    other = next((e for e in entries if e.suite and (e.suite == SAFETY) != is_safety), None)
    chosen = (_safety_files(current.report, current.key) if is_safety
              else _evaluation_files(current.report, current.key))
    primary = "Safety evidence JSON" if is_safety else "Evaluation JSON"
    _download_files({primary: chosen[primary]})
    with st.expander("Additional export formats"):
        st.caption(current.label)
        _download_files({label: item for label, item in chosen.items() if label != primary})
    if other:
        with st.expander("Download quality and safety together"):
            st.caption("Includes the selected report and the latest companion report.")
            st.text(f"{current.label}\n{other.label}")
            companion = (_evaluation_files(other.report, other.key) if is_safety
                         else _safety_files(other.report, other.key))
            archive = io.BytesIO()
            with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
                for content, filename, _ in (chosen | companion).values():
                    bundle.writestr(filename, content)
            st.download_button("Download all reports (ZIP)", archive.getvalue(),
                               f"verishield-{current.key}-{other.key}.zip", "application/zip", on_click="ignore")
            st.caption("Individual files from the companion report")
            with st.container(horizontal=True):
                _download_files(companion)


def _benchmark_metadata(report: RunReport | SafetyRun) -> None:
    runs = (report.baseline, report.hardened) if isinstance(report, SafetyRun) else (report,)
    with st.expander("Run details and evaluator settings"):
        for run in runs:
            st.text(f"{run.provider.identifier} · {run.provider.mode}")
            if not run.run_metadata:
                st.caption("This older report predates run metadata.")
            st.json(run.model_dump(mode="json", include={"run_metadata", "dataset", "provider",
                                                         "evaluator_versions"}), expanded=False)


def _run_identity(run: RunReport, label: str = "Run") -> None:
    metadata = run.run_metadata
    if metadata:
        finished = metadata.finished_at.astimezone(timezone.utc)
        st.caption(f"{label} ID {metadata.run_id} · Finished {finished:%d %b %Y, %H:%M:%S} UTC")
    else:
        st.caption(f"{label} ID unavailable in this older report. Use the report ID to identify this copy.")


def _compare_earlier(entry: Entry) -> None:
    candidates = earlier_runs(int(entry.key), entry.suite)
    with st.expander("Compare with an earlier run"):
        if not candidates:
            st.caption("Run the same suite again to compare two saved results.")
            return
        earlier_id = st.selectbox("Earlier run", [row.row_id for row in candidates],
                                  key=f"earlier-{entry.key}",
                                  format_func=lambda key: next(
                                      f"#{row.row_id} · {row.recorded_at:%d %b %H:%M:%S} UTC"
                                      for row in candidates if row.row_id == key))
        earlier = next(row.report for row in candidates if row.row_id == earlier_id)
        current = entry.report
        if isinstance(earlier, SafetyRun) and isinstance(current, SafetyRun):
            pairs = (("Without safeguards", earlier.baseline, current.baseline),
                     ("With safeguards", earlier.hardened, current.hardened))
        elif isinstance(earlier, RunReport) and isinstance(current, RunReport):
            pairs = (("Same suite", earlier, current),)
        else:
            st.warning("These reports use different benchmark types.")
            return
        try:
            comparisons = [(label, compare_repeats(before, after)) for label, before, after in pairs]
        except ValueError as error:
            st.warning(str(error))
            return
        st.caption(f"Earlier run #{earlier_id} → selected run #{entry.key}. A regression is a previous pass "
                   "that now fails or has an execution error.")
        for label, comparison in comparisons:
            delta = comparison.pass_rate_delta
            st.write(f"**{label}** · {len(comparison.regressions)} regressions · "
                     f"{len(comparison.improvements)} improvements · {delta * 100:+.1f} percentage points")
            if comparison.changes:
                st.dataframe([
                    {"Case": change.case_id, "Earlier": change.baseline, "Selected": change.candidate}
                    for change in comparison.changes
                ], hide_index=True)
            else:
                st.caption("No case outcomes changed.")


def _activity(entries: list[Entry]) -> None:
    count, recent = activity()
    with st.expander("Local benchmark activity"):
        st.caption(f"{count} saved quality runs · {len(dataset_for(FULL).cases) + len(SUITE.cases)} "
                   "distinct bundled cases across quality and safety.")
        for key in (FULL, SAFETY):
            latest = next((e for e in entries if e.suite == key), None)
            if latest and key == FULL:
                st.write(f"Full quality pass rate · {latest.report.metrics.overall.pass_rate:.1%} · #{latest.key}")
            elif latest:
                rate = assess(latest.report.baseline, latest.report.hardened).hardened["Safety pass"].rate
                st.write(f"Hardened safety pass rate · {rate:.1%} · #{latest.key}")
        if recent:
            st.dataframe(recent, hide_index=True)
        else:
            st.caption("Run a benchmark suite to save local history.")


def results(*, public: bool) -> None:
    st.subheader("Results")
    if not public:
        if "open_linked_run" in st.session_state:
            st.session_state.result_view = "Linked cases"
            st.session_state.linked_run = st.session_state.pop("open_linked_run")
        view = st.radio("View", ["Evaluated runs", "Security activity", "Linked cases"],
                        horizontal=True, key="result_view")
        if view != "Evaluated runs":
            try:
                from .activity_ui import show_activity
            except ModuleNotFoundError as error:
                if error.name != "argon2":
                    raise
                st.info("Install the local portal extra to review Northstar events. See Settings.")
                return
            show_activity(view)
            return
    selected = st.session_state.get("selected", "")
    last = st.session_state.get("last_check")
    entries = [last] if last else []
    # Avoid even computing canned results during an interactive public check.
    if public:
        if last and selected == last.key:
            st.caption("Viewing your latest session check. Bundled examples are separate.")
            if st.button("Browse benchmark examples"):
                st.session_state.selected = None
                st.session_state.pop("report_picker", None)
                st.rerun()
        else:
            entries.extend(public_examples())
    else:
        if st.session_state.get("failed_attempt"):
            entries.append(st.session_state.failed_attempt)
        saved = recent_runs(int(selected) if selected and selected.isdigit() else None)
        entries.extend(Entry(str(row.row_id), row.recorded_at, row.report) for row in saved)
    if not entries:
        st.info("No reports yet. Try a scenario for a session result or run a benchmark to save a report.")
        st.button("Start a test", type="primary", on_click=navigate, args=(NEW,))
        return
    by_key = {e.key: e for e in entries}
    if selected not in by_key:
        selected = next((e.key for e in entries if public and e.suite == FULL), entries[0].key)
    if len(entries) > 1:
        selected = st.selectbox("Choose a report", tuple(by_key), index=list(by_key).index(selected),
                                key="report_picker", format_func=lambda k: by_key[k].label)
    st.session_state.selected = selected
    entry = by_key[selected]
    report = entry.report
    if isinstance(report, ApplicationResult):
        origin = "Session only · Local application"
    elif isinstance(report, SessionCheck):
        origin = "Session only · Cached scenario" if report.name != CUSTOM else "Session only"
    else:
        origin = "Bundled example · Cached mock" if public else "Saved locally · Mock"
    st.caption(f"{origin} · Report ID {entry.key} · Recorded {entry.time:%d %b %Y, %H:%M:%S} UTC")
    if isinstance(report, ApplicationResult):
        st.caption("Provider · Connected application · Mode · Local HTTP")
        if report.run:
            _run_identity(report.run)
        _application_result(report)
    elif isinstance(report, SessionCheck):
        _interactive(report)
    else:
        info = report.hardened if isinstance(report, SafetyRun) else report
        provider = ("Northstar scripted baseline and hardened providers" if isinstance(report, SafetyRun)
                    else info.provider.identifier)
        st.write(f"**Northstar · {SUITES[entry.suite]}**")
        st.caption(f"Provider · {provider} · Mode · Mock · {info.dataset.dataset_id} v{info.dataset.version}")
        if isinstance(report, SafetyRun):
            _run_identity(report.baseline, "Baseline run")
            _run_identity(report.hardened, "Hardened run")
        else:
            _run_identity(report)
        _exports(entry, entries)
        if isinstance(report, SafetyRun):
            _safety(report)
        else:
            _quality(report)
        if not public:
            _compare_earlier(entry)
        _benchmark_metadata(report)
    st.divider()
    st.button("Start another test", type="primary", on_click=navigate, args=(NEW,))
    if not public:
        _activity(entries)
