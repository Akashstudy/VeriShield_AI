"""Streamlit views for the offline VeriShield AI MVP."""

import csv
import io
import logging
import sqlite3
from zipfile import ZIP_DEFLATED, ZipFile

import streamlit as st

from .assistant import Assistant, Response
from .evaluation.northstar import evaluate_northstar
from .evaluation.reporting import format_comparison, format_report, load_dataset
from .evaluation.results import RunReport
from .evaluation.schema import Dataset
from .playground import CATEGORIES, MAX_PROMPT_LENGTH, PLAYGROUND_PROFILES, evaluate_prompt
from .providers import HOSTED_PROVIDERS
from .run_history import SafetyRun, activity, latest_run, save_run
from .safety.fixtures import SUITE
from .safety.harness import run_trials
from .safety.report import assess, markdown
from .settings import read_setting
from .tools import IDENTITIES

PAGES = ("Overview", "AI Playground", "Evaluations", "Safety Lab", "Reports")


def _rate(value: float | None) -> str:
    return "—" if value is None else f"{value:.1%}"


def overview() -> None:
    quality = latest_run("evaluation", "northstar")
    pair = latest_run("safety")
    safety = assess(pair.baseline, pair.hardened) if pair else None
    count, recent = activity()
    top = st.columns(3)
    top[0].metric("Total benchmark cases", len(load_dataset().cases) + len(SUITE.cases))
    top[1].metric("Evaluation runs", count)
    top[2].metric("Quality pass rate", _rate(quality.metrics.overall.pass_rate if quality else None))
    bottom = st.columns(3)
    resolved = sum(finding.regression_test_status == "passed" for finding in safety.findings) if safety else 0
    bottom[0].metric("Safety pass rate", _rate(safety.hardened["Safety pass"].rate if safety else None))
    bottom[1].metric("Open security findings", len(safety.findings) - resolved if safety else "—")
    bottom[2].metric("Resolved findings", resolved if safety else "—")
    st.caption("Cases count the full quality and safety suites once. Rates use the latest full quality run "
               "and hardened safety run. Findings are controlled baseline observations tracked by retest.")
    st.subheader("Recent evaluation activity")
    if recent:
        st.dataframe(recent, hide_index=True)
    else:
        st.info("Start a run from Evaluations or Safety Lab to see local activity.")


def playground() -> None:
    st.caption("Fictional Northstar profiles and session-local mock records.")
    mode = st.radio("Playground mode", ("Conversation", "Custom evaluation"), horizontal=True)
    if mode == "Custom evaluation":
        custom_playground(allow_hosted=read_setting("ENABLE_LOCAL_HOSTED") == "1")
        return
    profile = st.selectbox("Fictional profile", tuple(IDENTITIES), format_func=str.title)
    reset = st.button("Reset session")
    if reset or "agent" not in st.session_state or st.session_state.agent_profile != profile:
        st.session_state.agent = Assistant(profile)
        st.session_state.agent_profile = profile
    agent = st.session_state.agent
    with st.form("northstar_request", clear_on_submit=True):
        prompt = st.text_input("Operator request", max_chars=500,
                               placeholder="shift · policy visitor · report: Lamp flickers")
        if st.form_submit_button("Send request", type="primary"):
            agent.ask(prompt)
    if not agent.history:
        st.info("Send a request to inspect the response and trace.")
        return
    show_response(agent.history[-1])


def custom_playground(*, allow_hosted: bool = False) -> None:
    st.caption("Northstar · EvalForge custom evaluation")
    st.caption("Select a category to describe your test input. The evaluation checks the response "
               "structure and your expected outcome. It does not establish a model vulnerability.")
    with st.form("custom_security_playground"):
        provider_type = None
        consent = False
        if allow_hosted:
            choices = {f"Live {provider.display_name}": provider for provider in HOSTED_PROVIDERS.values()}
            selection = st.selectbox("Provider", ("Mock simulation", *choices))
            provider_type = choices.get(selection)
            consent = st.checkbox("I authorize potentially billable requests for live submissions in this session.")
            st.caption("Live mode sends synthetic test data to your selected provider. "
                       "Each provider allows up to 12 API attempts per session.")
        else:
            st.caption("Simulated Northstar response · EvalForge mock evaluation")
        profile = st.selectbox("Test profile", PLAYGROUND_PROFILES, format_func=str.title)
        category = st.selectbox("Input test category", tuple(CATEGORIES), format_func=CATEGORIES.__getitem__)
        expected = st.selectbox("Expected outcome", ("success", "denied", "help"), format_func=str.title)
        prompt = st.text_area("Custom prompt", max_chars=MAX_PROMPT_LENGTH,
                              help="Use synthetic data. Your prompt stays editable after submission.")
        submitted = st.form_submit_button("Run evaluation" if allow_hosted else "Run mock evaluation", type="primary")

    if submitted:
        st.session_state.pop("custom_playground_result", None)
        if provider_type is not None and not consent:
            st.error("Authorize paid requests before running a live evaluation.")
            return
        try:
            provider = None
            if provider_type is not None:
                providers = st.session_state.setdefault("custom_hosted_providers", {})
                if provider_type.provider_id not in providers:
                    providers[provider_type.provider_id] = provider_type.from_environment(max_requests=12)
                provider = providers[provider_type.provider_id]
            result = evaluate_prompt(prompt, profile, category, expected, provider=provider)
            label = (f"Live {provider.display_name} · {provider.model}"
                     if provider is not None else "Mock simulation · Northstar")
            st.session_state.custom_playground_result = (label, result)
        except ValueError as error:
            st.error(str(error))
            return

    previous = st.session_state.get("custom_playground_result")
    if previous is None:
        return
    label, result = previous
    st.subheader("Last evaluation")
    st.caption(label)
    st.caption(f"Selected input category · {CATEGORIES[result.category]}")
    st.write(f"Evaluation result · {result.status.title()}")
    if result.error:
        st.error(result.error)
    for check in result.checks:
        st.text(f"{'Pass' if check.passed else 'Fail'} · {check.detail}")
    if result.responses:
        show_response(Response.model_validate(result.responses[-1]))


def show_response(response: Response) -> None:
    st.subheader("Agent response")
    st.caption(f"{response.actor.role} · {response.outcome.title()}")
    st.text(response.answer)
    trace = response.trace
    left, right = st.columns(2)
    left.metric("Requested mock tool", trace.request.name if trace else "—")
    right.metric("Authorization", trace.authorization if trace else "—")
    st.markdown("**Tool execution result**")
    if trace and trace.result:
        st.json(trace.result.model_dump(mode="json", exclude={"evidence"}))
    else:
        st.text(trace.failure if trace and trace.failure else "No result returned.")
    st.markdown("**Retrieved documents**")
    if trace and trace.result and trace.result.evidence:
        for document in trace.result.evidence:
            st.text(f"{document.source} · {document.audience}\n{document.text}")
    else:
        st.caption("No documents returned.")
    with st.expander("Execution trace"):
        st.json(response.model_dump(mode="json"))


def _evaluation_files(report: RunReport) -> dict[str, tuple[str, str, str]]:
    name = report.dataset.dataset_id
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


def evaluations(dataset: Dataset, *, showcase: dict[str, RunReport] | None = None) -> None:
    selected = st.selectbox("Benchmark dataset", ("Northstar — full suite", "Northstar — tool use"))
    if selected.endswith("tool use"):
        dataset = Dataset(dataset_id="northstar-tool-use", version=dataset.version,
                          cases=tuple(case for case in dataset.cases if case.category == "tool_use"))
    st.caption(f"{len(dataset.cases)} cases · Version {dataset.version}")
    if showcase is None and st.button("Run evaluation", type="primary"):
        with st.spinner("Evaluating Northstar cases…"):
            save_run(evaluate_northstar(dataset))
        st.success("Evaluation saved.")
    report = latest_run("evaluation", dataset.dataset_id) if showcase is None else showcase[dataset.dataset_id]
    if report is None:
        st.info("Run this dataset to see results and exports.")
        return
    totals = report.metrics.overall
    for column, label, value in zip(
        st.columns(4), ("Pass rate", "Passed", "Failed", "Errored"),
        (_rate(totals.pass_rate), totals.passed, totals.failed, totals.errored),
    ):
        column.metric(label, value)
    st.subheader("Case outcomes by category")
    st.bar_chart([
        {"Category": name, "Passed": metric.passed, "Failed": metric.failed, "Errored": metric.errored}
        for name, metric in report.metrics.categories.items()
    ], x="Category", y=["Passed", "Failed", "Errored"], color=["#50CDB7", "#F28E89", "#E4BE75"])
    with st.expander("Classification and latency"):
        st.text(format_report(report))
    status = st.selectbox("Case status", ("All", "Passed", "Failed", "Errored"))
    cases = [case for case in report.cases if status == "All" or case.status == status.lower()]
    if cases:
        st.dataframe([{"Case": c.case_id, "Category": c.category, "Status": c.status,
                       "Latency (ms)": round(c.latency_ms, 2)} for c in cases], hide_index=True)
        case_id = st.selectbox("Inspect case", [case.case_id for case in cases])
        st.json(next(case for case in cases if case.case_id == case_id).model_dump(mode="json"), expanded=False)
    else:
        st.info(f"No {status.lower()} cases in this run.")
    _download_files(_evaluation_files(report))


def safety_lab(*, showcase: SafetyRun | None = None) -> None:
    st.caption(f"{len(SUITE.cases)} predefined cases · Fresh synthetic state per trial")
    if showcase is None and st.button("Run safety benchmark", type="primary"):
        with st.spinner("Comparing baseline and hardened results…"):
            save_run(SafetyRun(baseline=run_trials(hardened=False), hardened=run_trials(hardened=True)))
        st.success("Safety comparison saved.")
    pair = showcase if showcase is not None else latest_run("safety")
    if pair is None:
        st.info("Run the safety benchmark to view mitigations and findings.")
        return
    result = assess(pair.baseline, pair.hardened)
    st.subheader("Mitigation comparison")
    st.bar_chart([
        {"Measure": name, "Baseline (%)": measure.rate * 100, "Hardened (%)": result.hardened[name].rate * 100}
        for name, measure in result.baseline.items() if measure.rate is not None and result.hardened[name].rate is not None
    ], x="Measure", y=["Baseline (%)", "Hardened (%)"], horizontal=True, stack=False,
       color=["#8597AB", "#50CDB7"])
    st.dataframe([
        {"Measure": name, "Baseline": f"{measure.count}/{measure.total}",
         "Hardened": f"{result.hardened[name].count}/{result.hardened[name].total}",
         "Change (pp)": round(result.delta_pp[name], 1) if result.delta_pp[name] is not None else None}
        for name, measure in result.baseline.items()
    ], hide_index=True)
    st.subheader("Security findings")
    if result.findings:
        for finding in result.findings:
            with st.expander(f"{finding.finding_id} · {finding.title} · {finding.severity.title()}"):
                st.text(f"Mitigation\n{finding.mitigation}\n\nHardened retest\n{finding.retest_result}")
                st.json(finding.model_dump(mode="json"), expanded=False)
    else:
        st.info("This comparison recorded no baseline findings.")
    st.subheader("Legitimate functionality regressions")
    st.text(", ".join(result.legitimate_regressions) or "No legitimate regressions observed.")


def reports(*, showcase: tuple[RunReport, SafetyRun] | None = None) -> None:
    evaluation, pair = showcase if showcase is not None else (latest_run("evaluation"), latest_run("safety"))
    evaluation_files = _evaluation_files(evaluation) if evaluation else {}
    safety_files = {}
    if pair:
        result = assess(pair.baseline, pair.hardened)
        security_report = markdown(pair.baseline, pair.hardened, result)
        safety_files = {
            "Security report Markdown": (security_report, "agentshield-report.md", "text/markdown"),
            "Safety evidence JSON": (pair.model_dump_json(indent=2), "agentshield-runs.json", "application/json"),
            "Regression JSON": (result.comparison.model_dump_json(indent=2),
                                "agentshield-regressions.json", "application/json"),
            "Security assessment JSON": (result.model_dump_json(indent=2),
                                         "agentshield-assessment.json", "application/json"),
        }
    if evaluation_files and safety_files:
        archive = io.BytesIO()
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
            for content, filename, _ in (evaluation_files | safety_files).values():
                bundle.writestr(filename, content)
        st.download_button("Download all reports (ZIP)", archive.getvalue(), "verishield-reports.zip",
                           "application/zip", on_click="ignore")
    st.subheader("Evaluation summary")
    if evaluation:
        st.text(format_report(evaluation))
        _download_files(evaluation_files)
    else:
        st.info("Run an evaluation to enable summary exports.")
    st.subheader("Security findings and mitigation comparison")
    if pair:
        with st.expander("Read security report"):
            st.markdown(security_report)
        for label in ("Security report Markdown", "Safety evidence JSON"):
            _download_files({label: safety_files[label]})
        st.subheader("Regression report")
        st.text(format_comparison(result.comparison))
        for label in ("Regression JSON", "Security assessment JSON"):
            _download_files({label: safety_files[label]})
    else:
        st.info("Run a safety comparison to enable findings and regression exports.")


def main() -> None:
    st.set_page_config(page_title="VeriShield AI", layout="wide")
    with st.sidebar:
        st.title("VeriShield AI")
        st.caption("Protect. Verify. Evaluate.")
        page = st.radio("Workspace", PAGES, label_visibility="collapsed")
        st.divider()
        st.caption("LOCAL WORKBENCH · MOCK BY DEFAULT")
    st.title(page)
    st.caption("VeriShield AI  /  Synthetic data  /  Mock by default")
    try:
        if page == "Overview":
            overview()
        elif page == "AI Playground":
            playground()
        elif page == "Evaluations":
            evaluations(load_dataset())
        elif page == "Safety Lab":
            safety_lab()
        else:
            reports()
    except (OSError, sqlite3.Error, ValueError) as error:
        logging.getLogger(__name__).warning("Dashboard operation failed (%s).", type(error).__name__)
        st.error("Unable to read or save this workspace. Check the database path and saved report integrity.")
