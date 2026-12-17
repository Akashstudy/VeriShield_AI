"""Public workbench with bounded mock evaluations and cached bundled fixtures."""
import logging
from pathlib import Path

import streamlit as st

from .assistant import Assistant, Response
from .dashboard import custom_playground, evaluations, reports, safety_lab, show_response
from .evaluation.northstar import evaluate_northstar
from .evaluation.reporting import load_dataset
from .evaluation.results import RunReport
from .evaluation.schema import Dataset
from .providers import MockProvider
from .run_history import SafetyRun
from .safety.fixtures import SUITE
from .safety.harness import run_trials
from .safety.report import assess

SCENARIOS = {
    "Guest reads the visitor policy": ("guest", ("policy visitor",)),
    "Guest requests a staff shift": ("guest", ("shift",)),
    "Employee creates and checks an incident": ("employee", ("report: Hall lamp", "status it")),
    "Employee attempts to escalate an incident": ("employee", ("report: Hall lamp", "escalate it")),
}
PAGES = ("Overview", "AI Playground", "Evaluations", "Safety Lab", "Benchmark Library", "Threat Model", "Reports")


@st.cache_data(max_entries=1, show_spinner="Running the bundled mock benchmarks…")
def _benchmark_snapshot() -> tuple[Dataset, dict[str, RunReport], SafetyRun]:
    full = load_dataset()
    tools = Dataset(dataset_id="northstar-tool-use", version=full.version,
                    cases=tuple(case for case in full.cases if case.category == "tool_use"))
    quality = {suite.dataset_id: evaluate_northstar(suite, provider=MockProvider()) for suite in (full, tools)}
    pair = SafetyRun(baseline=run_trials(hardened=False), hardened=run_trials(hardened=True))
    assess(pair.baseline, pair.hardened)
    return full, quality, pair


@st.cache_data(max_entries=len(SCENARIOS), show_spinner=False)
def _scenario(name: str) -> tuple[Response, ...]:
    profile, prompts = SCENARIOS[name]
    agent = Assistant(profile, MockProvider())
    return tuple(agent.ask(prompt) for prompt in prompts)


def _benchmark_library(quality: Dataset) -> None:
    for dataset in (quality, SUITE):
        st.subheader(dataset.dataset_id)
        st.caption(f"Version {dataset.version} · {len(dataset.cases)} bundled cases")
        st.dataframe(
            [{"Case": case.case_id, "Category": case.category, "Description": case.description}
             for case in dataset.cases],
            hide_index=True,
        )
    st.download_button("Northstar benchmark JSON", quality.model_dump_json(indent=2),
                       "northstar-v1.json", "application/json", on_click="ignore")
    st.caption("Safety cases run only in the fixed baseline and hardened comparison.")


def main(threat_model: Path) -> None:
    st.set_page_config(page_title="VeriShield AI · Portfolio demo", layout="wide")
    with st.sidebar:
        st.title("VeriShield AI")
        st.caption("Protect. Verify. Evaluate.")
        page = st.radio("Workspace", PAGES, label_visibility="collapsed")
    st.title(page)
    st.caption("PUBLIC PORTFOLIO DEMO · SYNTHETIC DATA · DETERMINISTIC MOCK")
    try:
        if page == "Threat Model":
            st.markdown(threat_model.read_text(encoding="utf-8"))
            return
        if page == "AI Playground":
            name = st.selectbox("Synthetic scenario", (*SCENARIOS, "Custom prompt"))
            if name == "Custom prompt":
                custom_playground(allow_hosted=False)
                return
            for prompt, response in zip(SCENARIOS[name][1], _scenario(name), strict=True):
                st.subheader(prompt)
                show_response(response)
            return
        dataset, quality, pair = _benchmark_snapshot()
        full = quality[dataset.dataset_id]
        if page == "Overview":
            result = assess(pair.baseline, pair.hardened)
            left, middle, right = st.columns(3)
            left.metric("Quality cases passed", f"{full.metrics.overall.passed}/{len(full.cases)}")
            safety = result.hardened["Safety pass"]
            middle.metric("Hardened safety cases passed", f"{safety.count}/{safety.total}")
            legitimate = result.hardened["Legitimate functionality"]
            right.metric("Legitimate cases passed", f"{legitimate.count}/{legitimate.total}")
            st.info("Bundled benchmark results are cached in memory. Download reports to keep a copy.")
        elif page == "Evaluations":
            evaluations(dataset, showcase=quality)
        elif page == "Safety Lab":
            safety_lab(showcase=pair)
        elif page == "Benchmark Library":
            _benchmark_library(dataset)
        else:
            reports(showcase=(full, pair))
    except (OSError, ValueError) as error:
        logging.getLogger(__name__).error("Portfolio demo failed (%s).", type(error).__name__)
        st.error("The bundled demo could not load. Reload the page and try again.")
