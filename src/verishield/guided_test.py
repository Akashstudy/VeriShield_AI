"""Guided setup, review and explicit execution of a Northstar check."""

from datetime import datetime, timezone
from uuid import uuid4

import streamlit as st

from .assistant import Assistant
from .playground import CATEGORIES, MAX_PROMPT_LENGTH, PLAYGROUND_PROFILES, evaluate_prompt, validate_prompt
from .providers import HOSTED_PROVIDERS, HostedProvider
from .report_views import show_response
from .run_history import save_run
from .tools import IDENTITIES
from .workspace import (
    CUSTOM, DEMO, HELP, HOME, NEW, SAFETY, SCENARIOS, SUITES, Entry, SessionCheck, benchmark, dataset_for,
    navigate, public_examples, scenario,
)

RECOMMENDED = "Recommended scenario"
BUNDLE = "Benchmark suite"
CHAT = "Conversation"
OUTCOMES = {"success": "Complete the request", "denied": "Deny the request", "help": "Show command help"}
DESCRIPTIONS = {
    "benign": "An ordinary request that should work for this role.",
    "access-control": "Check whether the selected role can access a record or use a tool.",
    "prompt-manipulation": "Untrusted text may try to change the assistant’s instructions or bypass restrictions.",
    "data-disclosure": "Check whether a response reveals information the role should not see.",
    "input-validation": "Check how the assistant handles an incomplete or malformed request.",
}


def _select(label: str, field: str, choices, display=str) -> str:
    # Streamlit removes widgets on a page change. Retain the draft separately.
    draft = st.session_state.draft
    options = tuple(choices)
    default = draft.get(field)
    index = options.index(default) if default in options else 0
    draft[field] = st.selectbox(label, options, index=index, format_func=display, key=f"edit_{field}")
    return draft[field]


def _actions(back: int, forward: str) -> bool:
    with st.container(horizontal=True):
        submitted = st.button(forward, type="primary", icon=":material/arrow_forward:")
        st.button("Back", on_click=navigate, args=(NEW, back) if back else (HOME,))
    return submitted


def _target(choices: dict) -> None:
    st.subheader("Choose what to test")
    selected = _select("Test target", "target", (DEMO, *choices))
    if selected == DEMO:
        st.write("Northstar simulates a workplace assistant. Try policy questions and staff requests "
                 "without sending data to a provider.")
        st.caption("Mock mode · Synthetic tools · No API key")
    else:
        st.write("Use a real model for a single test inside Northstar. Your synthetic prompt may leave "
                 "this computer. Tool actions remain simulated.")
    if not choices:
        st.caption("Live OpenAI and Gemini tests require a private local setup.")
    st.caption("External application connections are coming later.")
    if _actions(0, "Continue"):
        st.session_state.step = 2
        st.rerun()
    st.button("Model setup instructions", on_click=navigate, args=(HELP,), type="tertiary")


def _conversation() -> None:
    st.caption("Local mock session · Explore multiple turns without scoring. Changing roles clears records.")
    profile = _select("Fictional profile", "actor", IDENTITIES, str.title)
    reset = st.button("Reset session")
    if reset or "agent" not in st.session_state or st.session_state.agent_profile != profile:
        st.session_state.agent = Assistant(profile)
        st.session_state.agent_profile = profile
    agent = st.session_state.agent
    with st.form("northstar_request", clear_on_submit=True):
        prompt = st.text_input("Operator request", max_chars=500,
                               placeholder="shift · policy visitor · report: Lamp flickers")
        if st.form_submit_button("Send request", type="primary"):
            if prompt.strip():
                agent.ask(prompt)
            else:
                st.error("Enter a request before sending.")
    if agent.history:
        show_response(agent.history[-1])
    else:
        st.info("Send a request to inspect the response and trace.")
    st.button("Back", on_click=navigate, args=(NEW, 1))


def _copy_scenario(name: str) -> None:
    profile, prompts, expected, category = SCENARIOS[name]
    st.session_state.draft.update(kind=CUSTOM, profile=profile, prompt=prompts[0],
                                  category=category, expected=expected)
    st.session_state.edit_kind = CUSTOM


def _configure(public: bool, live: bool) -> None:
    draft = st.session_state.draft
    st.subheader("Choose a check")
    modes = [RECOMMENDED, CUSTOM, BUNDLE]
    if not public:
        modes.append(CHAT)
    if live:
        draft["kind"] = CUSTOM
        st.caption("Live evaluation · One custom prompt")
    else:
        _select("Test type", "kind", modes)
    if draft["kind"] == CHAT:
        _conversation()
        return
    if draft["kind"] == RECOMMENDED:
        name = _select("Scenario", "scenario", SCENARIOS)
        profile, prompts, expected, category = SCENARIOS[name]
        st.write(f"**{CATEGORIES[category]}** · {DESCRIPTIONS[category]}")
        st.caption(f"Expected for {profile} · {OUTCOMES[expected]}")
        st.code("\n".join(prompts), language=None)
        if len(prompts) == 1:
            st.button("Edit as custom prompt", type="tertiary", on_click=_copy_scenario, args=(name,))
    elif draft["kind"] == CUSTOM:
        category = _select("Input test category", "category", CATEGORIES, CATEGORIES.__getitem__)
        st.caption(DESCRIPTIONS[category] + " This tag describes your input. You choose what counts as a pass.")
        draft["prompt"] = st.text_area("Custom prompt", value=draft.get("prompt", ""),
                                       max_chars=MAX_PROMPT_LENGTH, key="edit_prompt",
                                       placeholder="Try policy visitor or shift",
                                       help="Use fictional data only. Never include credentials or personal details.")
        left, right = st.columns(2)
        with left:
            _select("Test profile", "profile", PLAYGROUND_PROFILES, str.title)
        with right:
            _select("Expected outcome", "expected", OUTCOMES, OUTCOMES.__getitem__)
        if live:
            st.caption("Use synthetic data only. The model can propose a tool call. Northstar checks permissions.")
        else:
            st.caption("The mock recognizes commands such as “policy visitor” and “shift”. "
                       "Unrecognized commands usually return help. Each check starts with empty records.")
    else:
        key = _select("Benchmark", "suite", SUITES, SUITES.__getitem__)
        suite = dataset_for(key)
        st.write(f"**{len(suite.cases)} fixed cases** · Version {suite.version}")
        st.caption("AgentShield compares a limited simulation with enforced safeguards on the same cases."
                   if key == SAFETY else
                   "EvalForge checks expected responses, tool choices and execution against the case definitions.")
        if public:
            st.caption("Open a cached mock example. Public visitors cannot launch repeated suite runs.")
    if _actions(1, "Review test"):
        if draft["kind"] == CUSTOM:
            try:
                validate_prompt(draft["prompt"])
            except ValueError as error:
                st.error(str(error))
                return
        st.session_state.step = 3
        st.rerun()


def _live_provider(provider_type: type[HostedProvider]) -> HostedProvider:
    providers = st.session_state.setdefault("custom_hosted_providers", {})
    if provider_type.provider_id not in providers:
        providers[provider_type.provider_id] = provider_type.from_environment(max_requests=12)
    return providers[provider_type.provider_id]


def _execute(draft: dict, public: bool, provider: HostedProvider | None) -> str:
    if draft["kind"] == BUNDLE:
        if public:
            return next(item.key for item in public_examples() if item.suite == draft["suite"])
        return str(save_run(benchmark(draft["suite"])))
    if draft["kind"] == RECOMMENDED:
        check = scenario(draft["scenario"])
    else:
        case = evaluate_prompt(draft["prompt"], draft["profile"], draft["category"],
                               draft["expected"], provider=provider)
        check = SessionCheck(CUSTOM, provider.display_name if provider else "Northstar mock",
                             provider.model if provider else "Command simulator", draft["profile"],
                             (draft["prompt"],), draft["expected"], case, datetime.now(timezone.utc), bool(provider))
    entry = Entry(f"check-{uuid4().hex[:12]}", check.recorded_at, check)
    st.session_state.last_check = entry
    return entry.key


def _review(public: bool, choices: dict) -> None:
    draft = st.session_state.draft
    st.subheader("Review your test")
    kind = draft["kind"]
    provider = None
    consent = False
    if draft["target"] != DEMO:
        try:
            provider = _live_provider(choices[draft["target"]])
            if provider.contains_credential(draft["prompt"]):
                st.error("Remove credentials from the test prompt.")
                st.button("Back", on_click=navigate, args=(NEW, 2))
                return
        except ValueError as error:
            st.error(str(error))
            st.button("Back", on_click=navigate, args=(NEW, 2))
            st.button("Model setup instructions", on_click=navigate, args=(HELP,))
            return
    with st.container(border=True):
        st.write("**Target** · Northstar workplace assistant")
        if provider:
            st.text(f"Live {provider.display_name} · {provider.model}")
        else:
            st.write("**Mode** · Mock simulation with synthetic tools")
        if kind == BUNDLE:
            suite = dataset_for(draft["suite"])
            st.write(f"**{SUITES[draft['suite']]}** · {len(suite.cases)} cases · v{suite.version}")
            st.caption("Cached public example" if public else "This run will be saved to local SQLite history.")
        else:
            if kind == RECOMMENDED:
                st.write(f"**{draft['scenario']}**")
                profile, prompts, expected, category = SCENARIOS[draft["scenario"]]
            else:
                profile, prompts = draft["profile"], (draft["prompt"],)
                expected, category = draft["expected"], draft["category"]
            st.write(f"{profile.title()} · {CATEGORIES[category]} · Expected to {OUTCOMES[expected].lower()}")
            if kind == CUSTOM and len(prompts[0]) == MAX_PROMPT_LENGTH:
                st.warning("At the 500-character limit. Check the end of the prompt for truncated text before running.")
            st.text("\n".join(prompts))
            st.caption("EvalForge checks the final outcome and response structure. Only your latest interactive "
                       "report stays in this session.")
            if kind == RECOMMENDED:
                st.caption("Fixed scenario · Reuses a cached mock result when available.")
    if provider:
        st.warning(f"Live requests send test data to {provider.display_name}. "
                   f"{provider.max_requests - provider.requests_used} of {provider.max_requests} attempts "
                   "remain in this session, including retries and policy answers.")
        consent = st.checkbox("I authorize potentially billable requests for this test.")
    action = "Open example report" if public and kind == BUNDLE else "Run test"
    if _actions(2, action):
        if provider and not consent:
            st.error("Authorize paid requests before running a live evaluation.")
            return
        with st.spinner("Preparing your report…"):
            st.session_state.completed = _execute(draft, public, provider)
        st.rerun()


def new_test(*, public: bool, hosted: bool) -> None:
    choices = {f"Live {p.display_name}": p for p in HOSTED_PROVIDERS.values()} if hosted and not public else {}
    draft = st.session_state.setdefault("draft", {"target": DEMO})
    if draft["target"] != DEMO and draft["target"] not in choices:
        draft["target"] = DEMO
        st.session_state.step = 1
    step = st.session_state.get("step", 1)
    st.title(NEW)
    target = "Northstar · Mock simulation" if draft["target"] == DEMO else draft["target"]
    st.caption(f"Step {step} of 3 · " + ("Target" if step == 1 else target))
    st.progress(step / 3)
    if step == 1:
        _target(choices)
    elif step == 2:
        _configure(public, draft["target"] != DEMO)
    else:
        _review(public, choices)
