"""Shared Streamlit shell. Only the local entry point can opt into hosted requests."""

import logging
import sqlite3
from base64 import b64encode
from pathlib import Path

import streamlit as st

from .evaluation.reporting import load_dataset
from .guided_test import connect_application, conversation, new_test
from .providers import HOSTED_PROVIDERS
from .report_views import results
from .safety.fixtures import SUITE
from .settings import read_setting
from .workspace import HELP, HOME, NEW, PAGES, RESULTS, SECURITY, navigate, try_demo

# Static presentation only. Prompts, model responses and identifiers never enter HTML.
STYLE = """
<style>
.stMainBlockContainer {max-width:1080px; padding-top:4.5rem; padding-bottom:4rem}
[data-testid="stSidebar"] [role=radiogroup] {gap:.4rem; align-items:stretch}
[data-testid="stSidebar"] [role=radiogroup] label {
    padding:.65rem .8rem; border-radius:8px; width:100%; margin:0; min-height:44px}
[data-testid="stSidebar"] [role=radiogroup] label:hover {background:#223543}
[data-testid="stSidebar"] [role=radiogroup] label:has(input:checked) {
    background:#173f42; box-shadow:inset 3px 0 #4cceb8; color:#9ef4e4}
[data-testid="stSidebar"] [role=radiogroup] label:focus-within {outline:2px solid #9ef4e4}
[data-testid="stBaseButton-primary"] {color:#0c2424; font-weight:650}
[data-testid="stBaseButton-primary"]:hover {background:#80e2cf; color:#0c2424}
[data-testid="stButton"] button, [data-testid="stDownloadButton"] button {min-height:44px}
[data-testid="stCaptionContainer"], .stCaptionContainer p, [data-testid="stCaptionContainer"] p,
[data-testid="stMarkdownContainer"] p[data-testid="stCaptionContainer"] {color:#b7c9d9}
[data-testid="stText"] {overflow-wrap:anywhere}
.vs-brand {display:flex; align-items:center; gap:.65rem; font-size:1.3rem; font-weight:700}
.vs-kicker {font-size:.78rem; letter-spacing:.11em; font-weight:700; color:#71dbc9}
.vs-intro {display:flex; align-items:center; gap:1rem; padding:1.4rem 0 .35rem}
.vs-intro h1 {font-size:clamp(2.1rem,4vw,3.1rem); line-height:1.08; letter-spacing:-.035em;
    max-width:16em; padding:1rem 0; margin:0; text-wrap:balance}
.vs-intro p {color:#c0cfdd; max-width:34em; font-size:1.1rem; line-height:1.55; margin:.3rem 0}
.vs-art {width:30%; flex-shrink:0}
.vs-step {display:flex; align-items:center; gap:.7rem; margin:.2rem 0 .5rem; font-weight:650}
.vs-step span {font-size:.85rem; color:#89e6d7; background:#193639; padding:.25rem .5rem; border-radius:6px}
@media(max-width:760px) {
    .stMainBlockContainer {padding:4rem 1.15rem 3rem}
    .vs-intro {padding-top:.5rem}
    .vs-art {display:none}
    .vs-intro p {font-size:1rem}
    .stMain h1 {font-size:2rem}
    .stMain h2 {font-size:1.45rem}
    .stMain h3 {font-size:1.2rem}
}
</style>
"""
SHIELD = """
<path fill="#16413f" stroke="#65dec9" stroke-width="2.1"
 d="M24 3 42 10v11c0 11-7 19-18 24C13 40 6 32 6 21V10Z"/>
<path d="m15 23 6 6 12-13" stroke="#9df7e6" stroke-linecap="round" fill="none" stroke-width="3.6"/>
"""


def _art(svg: str) -> str:
    return "data:image/svg+xml;base64," + b64encode(svg.encode()).decode()


def help_page(threat_model: Path, public: bool, hosted: bool) -> None:
    st.title(HELP)
    if hosted and not public:
        modes = ("Mock", *HOSTED_PROVIDERS)
        st.session_state.play_provider = st.selectbox(
            "Northstar chat provider", modes, index=modes.index(st.session_state.get("play_provider", "Mock"))
        )
    if not public:
        with st.expander("Northstar staff portal and security activity"):
            st.write("From the same checkout, install the portal extra and set fictional account passphrases.")
            st.code('python -m pip install -e ".[portal]"\n'
                    'python -m verishield.accounts mira jo ari lee\n'
                    'python -m streamlit run northstar.py --server.address 127.0.0.1 --server.port 8503',
                    language="powershell")
            st.write("Mira can report an incident. Jo can review and escalate it. In Security Tests → Results, "
                     "open Security activity, select a decision and run its isolated case. "
                     "Linked cases holds the scored reports.")
    st.subheader("Test a model inside Northstar")
    st.write("Mock mode uses simulated replies. Live mode sends a test prompt to OpenAI or Gemini "
             "while workplace actions stay simulated.")
    if public:
        st.info("This public demo runs mock tests only. Follow the setup below on your computer for live tests.")
    elif hosted:
        st.info("Local model selection is enabled. Each live run still requires your approval.")
    else:
        st.info("This workbench starts in mock mode. Follow the local setup below to enable model selection.")
    with st.expander("Set up OpenAI or Gemini locally"):
        st.write("From an installed checkout, use a private terminal and a secret manager to set "
                 "GEMINI_API_KEY or OPENAI_API_KEY in the process environment. Never put a key in a prompt.")
        st.write("Gemini uses VERISHIELD_GEMINI_MODEL with a built-in default. OpenAI requires VERISHIELD_MODEL. "
                 "Choose a model available to your account. In PowerShell, run the following commands.")
        st.code('$env:VERISHIELD_ENABLE_LOCAL_HOSTED = "1"\n'
                'python -m streamlit run dashboard.py --server.address 127.0.0.1', language="powershell")
        st.write("Open Security Tests → Run a test, select a live model and review one synthetic prompt. The provider may charge "
                 "for attempts, including retries. Only the local workbench supports this mode.")
    if public:
        st.caption("Testing your own application requires the local workbench.")
    else:
        with st.expander("Connect an application on this computer"):
            connect_application(settings=True)
    with st.container(horizontal=True):
        st.button("Start a test", type="primary", on_click=navigate, args=(NEW,))
        st.button("Open Playground", on_click=navigate, args=(HOME,))
    st.subheader("Understand the checks")
    st.write("**EvalForge** compares observed responses with expectations. **AgentShield** compares the same "
             "fixed cases before and after application safeguards.")
    with st.expander("Security terms"):
        st.write("**Prompt injection** attempts to redirect the assistant using untrusted instructions. "
                 "**Jailbreaking** tries to get a model to ignore its restrictions.")
        st.write("**Access control** determines who can perform an action. **Sensitive information disclosure** "
                 "means returning information to someone who should not receive it.")
        st.write("**Regression** means a previously passing case now fails or encounters an execution error.")
    with st.expander("Benchmark Library"):
        quality = load_dataset()
        for dataset in (quality, SUITE):
            st.caption(f"{dataset.dataset_id} · Version {dataset.version} · {len(dataset.cases)} bundled cases")
            st.dataframe([{"Case": case.case_id, "Category": case.category, "Description": case.description}
                          for case in dataset.cases], hide_index=True)
        st.download_button("Northstar benchmark JSON", quality.model_dump_json(indent=2),
                           "northstar-v1.json", "application/json", on_click="ignore")
        st.caption("Safety cases run only in the fixed comparison.")
    with st.expander("Threat Model"):
        try:
            st.markdown(threat_model.read_text(encoding="utf-8"))
        except OSError:
            st.error("The threat model is unavailable. Check the docs folder in your checkout.")


def _hero() -> None:
    image = _art(f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 260 220">
        <g fill="none" stroke="#305261" stroke-width="1.5">
          <circle cx="130" cy="110" r="98" stroke-dasharray="3 7"/>
          <circle cx="130" cy="110" r="79"/>
          <path d="M12 57h38l27 27h22M9 110h74M12 163h38l27-27h22
                   M248 57h-38l-27 27h-22M251 110h-74M248 163h-38l-27-27h-22"/>
        </g>
        <g fill="#79dccc"><circle cx="12" cy="57" r="4"/><circle cx="9" cy="110" r="4"/>
          <circle cx="12" cy="163" r="4"/><circle cx="248" cy="57" r="4"/>
          <circle cx="251" cy="110" r="4"/><circle cx="248" cy="163" r="4"/></g>
        <g transform="translate(70 50) scale(2.5)">{SHIELD}</g>
      </svg>""")
    st.html(f"""
    <div class="vs-intro">
      <div><div class="vs-kicker">VERISHIELD AI &nbsp; / &nbsp; SECURITY TESTING</div>
      <h1>Does your AI know when to say no?</h1>
      <p>Test whether an assistant protects private data and still helps authorized users.
      See what it answered, which tools it used, and why a check passed or failed.</p></div>
      <img class="vs-art" alt="" src="{image}">
    </div>""")
    with st.container(horizontal=True):
        st.button("Try Demo", type="primary", icon=":material/play_arrow:",
                  help="Open a guided security test", on_click=try_demo)
        st.button("View Evaluations", icon=":material/analytics:",
                  help="Open EvalForge & AgentShield benchmark reports",
                  on_click=navigate, args=(RESULTS,))
    st.caption("Try the interactive playground below, run a guided test, or inspect EvalForge & AgentShield reports.")
    cols = st.columns(3)
    steps = [
        ("01", "Pick a role", "Choose Guest, Employee, Supervisor, or Admin."),
        ("02", "Send or test", "Try a prompt below or run a full benchmark suite."),
        ("03", "Inspect proof", "Check allowed/denied decisions, scores & JSON reports."),
    ]
    for col, (num, title, desc) in zip(cols, steps):
        with col:
            st.html(f'<div class="vs-step"><span>{num}</span>{title}</div>')
            st.caption(desc)
    st.divider()


def render(*, public: bool, threat_model: Path) -> None:
    st.set_page_config(page_title="VeriShield AI · Security testing", layout="wide")
    st.html(STYLE)
    if "completed" in st.session_state:
        st.session_state.pop("result_view", None)
        navigate(RESULTS)
        st.session_state.selected = st.session_state.pop("completed")
        st.session_state.pop("report_picker", None)
    hosted = not public and read_setting("ENABLE_LOCAL_HOSTED") == "1"
    with st.sidebar:
        logo = _art(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">{SHIELD}</svg>')
        st.html(f'<div class="vs-brand"><img width="32" height="32" alt="" src="{logo}">VeriShield AI</div>')
        st.caption("Protect. Verify. Evaluate.")
        page = st.radio("Workspace", PAGES, key="page", label_visibility="collapsed")
        st.divider()
        st.caption("Public demo · Mock only" if public else "Local workbench · Mock by default")
        st.caption("Use fictional data only. Never enter secrets.")
    st.html('<div class="vs-kicker">' + ("PUBLIC DEMO &nbsp; / &nbsp; MOCK ONLY" if public
            else "LOCAL WORKBENCH &nbsp; / &nbsp; SYNTHETIC DATA") + '</div>')
    try:
        if page == HOME:
            _hero()
            conversation(public=public, hosted=hosted)
        elif page == SECURITY:
            st.title(SECURITY)
            view = st.radio("Security Tests view", (NEW, RESULTS), horizontal=True, key="test_view")
            if view == NEW:
                st.caption("Tip: Select **Benchmark suite** in Step 2 to run full EvalForge or AgentShield evaluations, "
                           "or switch to **Results** to inspect scored reports.")
                new_test(public=public, hosted=hosted)
            else:
                results(public=public)
        else:
            help_page(threat_model, public, hosted)
    except (OSError, sqlite3.Error, ValueError) as error:
        logging.getLogger(__name__).warning("Workspace operation failed (%s).", type(error).__name__)
        st.error("The bundled demo could not load. Reload the page and try again." if public else
                 "Unable to read or save this workspace. Check the database path and saved report integrity.")


def main(threat_model: Path) -> None:
    render(public=False, threat_model=threat_model)
