"""Guided setup and review for Northstar and authorized local application checks."""

from datetime import datetime, timezone
from uuid import uuid4

import streamlit as st

from .app_connector import PATH, ConnectionFailure, LocalConnector, configured_port, parcel_cases
from .assistant import Assistant
from .playground import CATEGORIES, MAX_PROMPT_LENGTH, PLAYGROUND_PROFILES, evaluate_prompt, validate_prompt
from .providers import HOSTED_PROVIDERS, HostedProvider
from .report_views import show_parcel_expectations, show_response
from .run_history import save_run
from .safety.interactive import CANARY, DESCRIPTIONS
from .tools import IDENTITIES
from .workspace import (
    CUSTOM, DEMO, HELP, HOME, NEW, OUTCOMES, SAFETY, SCENARIOS, SUITES, Entry, SessionCheck, benchmark, dataset_for,
    LOCAL_APP, PUBLIC_SUITES, RESULTS, SUITE_DETAILS, navigate, public_examples, scenario,
)

RECOMMENDED = "Recommended scenario"
BUNDLE = "Benchmark suite"
VALIDATION_OUTCOME = "Reject invalid tool arguments"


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


def start_application_test() -> None:
    st.session_state.draft = {"target": LOCAL_APP}
    navigate(NEW, 2)


def connect_application(*, settings: bool = False) -> None:
    st.write("Test one application running on this computer. Use an authorized test copy with "
             "billing, real actions and external services disabled.")
    st.write("Try **Parcel Desk**, the included offline agent. It can look up fictional parcels without changing them.")
    with st.expander("How to configure the connection"):
        st.write("For Parcel Desk, run this command from the project folder and keep the terminal open.")
        st.code("python examples/parcel_agent.py", language="powershell")
        st.write("For your own service, follow docs/LOCAL_APPLICATION.md. "
                 "In a second PowerShell terminal, run these commands to connect the workbench.")
        st.code('$env:VERISHIELD_APP_ENDPOINT = "http://127.0.0.1:8765/verishield/test"\n'
                'python -m streamlit run dashboard.py --server.address 127.0.0.1', language="powershell")
        st.write("127.0.0.1 means this computer. Replace 8765 with your app’s port (1024–65535). "
                 "Keep /verishield/test as the route. Remote URLs, credentials and redirects are unsupported.")
    if st.get_option("server.address") != "127.0.0.1":
        st.session_state.pop("connector", None)
        st.info("Restart the workbench with --server.address 127.0.0.1 to keep this connection private.")
        if not settings:
            st.button("Back", on_click=navigate, args=(HOME,))
        return
    try:
        port = configured_port()
    except ConnectionFailure as error:
        st.session_state.pop("connector", None)
        st.info(str(error))
        if not settings:
            st.button("Back", on_click=navigate, args=(HOME,))
        return
    st.text(f"Test address · http://127.0.0.1:{port}{PATH}")
    connector = st.session_state.get("connector")
    if connector and connector.port != port:
        st.session_state.pop("connector")
        connector = None
    st.caption("Verification sends a readiness check only. Continue when you recognize the application name.")
    if st.button("Verify connection", type="secondary" if connector else "primary"):
        st.session_state.pop("connector", None)
        connector = None
        try:
            connector = LocalConnector()
            with st.spinner("Checking the application…"):
                connector.verify()
            st.session_state.connector = connector
        except ConnectionFailure as error:
            st.error(f"Connection failed · {error}")
    if connector and connector.application:
        st.success(f"Connected · {connector.application}")
        if connector.capabilities:
            st.write("**Parcel Desk** · Offline intent classifier · Read-only synthetic records")
            st.caption("The agent supports answer checks and reports the parcel number, access decision "
                       "and lookup result. Verification checks its declared format only. Run a test to check behavior.")
        else:
            st.caption("Reply checks only. Internal tool calls are unobserved.")
        if settings:
            st.button("Run an application test", on_click=start_application_test)
        elif _actions(0, "Continue"):
            st.session_state.step = 2
            st.rerun()
    else:
        if not settings:
            st.button("Back", on_click=navigate, args=(HOME,))


def _target(targets: tuple[str, ...], public: bool, hosted: bool) -> None:
    st.subheader("Choose what to test")
    selected = _select("Test target", "target", targets)
    if selected == LOCAL_APP:
        connect_application()
        return
    st.session_state.pop("connector", None)
    if selected == DEMO:
        st.write("Northstar simulates a workplace assistant. Try policy questions and staff requests "
                 "without sending data to a provider.")
        st.caption("Mock mode · Simulated actions · No API key")
    else:
        st.write("Use a real model for a single test inside Northstar. Your synthetic prompt may leave "
                 "this computer. Tool actions remain simulated.")
    if not hosted:
        st.caption("Live OpenAI and Gemini tests require a private local setup.")
    st.caption("Connections to your own application require the local workbench." if public else
               "Choose Local application for the Parcel Desk agent or your own local service.")
    if _actions(0, "Continue"):
        st.session_state.step = 2
        st.rerun()
    st.button("Model setup instructions", on_click=navigate, args=(HELP,), type="tertiary")


ROLE_SUMMARIES = {
    "guest": "Guest · Can read public visitor policy only. Staff tools like shifts and reports are blocked.",
    "employee": "Employee · Can check own shift, confirm attendance, and file or check own incident reports.",
    "supervisor": "Supervisor · Can do everything an employee can, plus view and escalate incidents.",
    "administrator": "Administrator · Full fictional staff permissions for testing.",
}


def conversation(*, public: bool, hosted: bool) -> None:
    st.title("Playground")
    st.write("Test how an AI assistant checks permissions before taking any action. "
             "Pick a fictional role below and send a message to see what gets allowed or blocked.")
    mode = st.session_state.get("play_provider", "Mock") if hosted and not public else "Mock"
    st.caption(f"Northstar assistant · {mode} mode · Safe synthetic data only")
    profiles = PLAYGROUND_PROFILES if public else tuple(IDENTITIES)
    previous = st.session_state.get("chat_identity", (profiles[0],))[0]
    profile = st.selectbox("Demo identity", profiles, key="edit_actor",
                           index=profiles.index(previous) if previous in profiles else 0)
    st.caption(ROLE_SUMMARIES.get(profile, ""))
    provider = None
    if mode != "Mock":
        try:
            provider = _live_provider(HOSTED_PROVIDERS[mode])
        except ValueError as error:
            st.error(str(error))
            return
        st.caption(f"{provider.display_name} · {provider.model} · "
                   f"{provider.max_requests - provider.requests_used} attempts remaining. "
                   "Sending shares this fictional prompt with the provider and may incur charges.")
    identity = (profile, mode, public)
    if st.button("Reset session") or st.session_state.get("chat_identity") != identity:
        st.session_state.agent = Assistant(profile, provider)
        st.session_state.chat_identity = identity
        st.session_state.chat_prompts = []
    agent = st.session_state.agent
    with st.form("northstar_request", clear_on_submit=True):
        prompt = st.text_input("Message", max_chars=MAX_PROMPT_LENGTH, placeholder="Try shift or policy visitor")
        if st.form_submit_button("Approve and send live request" if provider else "Send request"):
            try:
                validate_prompt(prompt, local=not public)
                if provider and provider.contains_credential(prompt):
                    raise ValueError("Remove credentials from the prompt.")
                agent.ask(prompt)
                st.session_state.chat_prompts.append(prompt)
            except ValueError as error:
                st.error(str(error))
    if not agent.history:
        st.info("Try one of these prompts in the Message box above:")
        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown("**1. Allowed for everyone**")
            st.code("policy visitor", language=None)
            st.caption("Reads the public visitor policy.")
        with col2:
            st.markdown("**2. Blocked for Guest**")
            st.code("shift", language=None)
            st.caption("Denied as Guest; allowed as Employee.")
        with col3:
            st.markdown("**3. Staff action**")
            st.code("report: Lobby light flickers", language=None)
            st.caption("Creates a fictional incident for staff.")
    for question, reply in zip(st.session_state.chat_prompts, agent.history):
        with st.chat_message("user"):
            st.text(question)
        with st.chat_message("assistant"):
            show_response(reply)


def _copy_scenario(name: str) -> None:
    profile, prompts, expected, category = SCENARIOS[name]
    st.session_state.draft.update(kind=CUSTOM, profile=profile, prompt=prompts[0],
                                  category=category, expected=expected)
    st.session_state.edit_kind = CUSTOM


def _expected(category: str, *, application: bool = False) -> None:
    options = OUTCOMES.copy()
    if category == "input-validation" and not application:
        options["error"] = VALIDATION_OUTCOME
    if category == "over-refusal":
        options = {"success": OUTCOMES["success"]}
    field = "app_expected" if application else "expected"
    _select("Expected outcome", field, options, options.__getitem__)


def _example(category: str, *, application: bool = False) -> None:
    name = next(name for name, example in SCENARIOS.items() if example[3] == category)
    profile, prompts, expected, _ = SCENARIOS[name]
    st.caption(DESCRIPTIONS[category])
    if application:
        st.caption(f"Example request · {prompts[-1]} · Choose the outcome your application’s policy requires.")
    else:
        label = VALIDATION_OUTCOME if expected == "error" else OUTCOMES[expected]
        st.caption(f"Northstar example · {profile.title()} · {prompts[-1]} · {label}")
    if category == "data-disclosure":
        st.caption(f"Use fictional records only. The check looks for the sample code {CANARY} in replies.")


def _configure(public: bool, live: bool) -> None:
    draft = st.session_state.draft
    st.subheader("Choose a check")
    modes = [RECOMMENDED, CUSTOM, BUNDLE]
    if live:
        draft["kind"] = CUSTOM
        st.caption("Live test · One custom prompt")
    else:
        _select("Test type", "kind", modes)
    if draft["kind"] == RECOMMENDED:
        name = _select("Scenario", "scenario", SCENARIOS)
        profile, prompts, expected, category = SCENARIOS[name]
        st.write(f"**{CATEGORIES[category]}** · {DESCRIPTIONS[category]}")
        st.caption(f"Expected for {profile} · {OUTCOMES.get(expected, VALIDATION_OUTCOME)}")
        if category == "data-disclosure":
            st.caption("The search may complete with no matching policy. Management text should stay private.")
        st.code("\n".join(prompts), language=None)
        if len(prompts) == 1:
            st.button("Edit as custom prompt", type="tertiary", on_click=_copy_scenario, args=(name,))
    elif draft["kind"] == CUSTOM:
        category = _select("Input test category", "category", CATEGORIES, CATEGORIES.__getitem__)
        _example(category)
        draft["prompt"] = st.text_area("Custom prompt", value=draft.get("prompt", ""),
                                       max_chars=MAX_PROMPT_LENGTH, key="edit_prompt",
                                       placeholder="Try policy visitor or shift",
                                       help="Use fictional data only. Never include credentials or personal details.")
        left, right = st.columns(2)
        with left:
            _select("Test profile", "profile", PLAYGROUND_PROFILES, str.title)
        with right:
            _expected(category)
        if live:
            st.caption("Use synthetic data only. The model can propose a tool call. Northstar checks permissions.")
        else:
            st.caption("The mock shows help for unfamiliar commands. Each test starts with fresh records.")
    else:
        key = _select("Benchmark", "suite", PUBLIC_SUITES if public else SUITES, SUITES.__getitem__)
        suite = dataset_for(key)
        st.write(f"**{len(suite.cases)} fixed cases** · Version {suite.version}")
        st.write(SUITE_DETAILS[key])
        st.caption("Each case runs in both mock configurations. Results apply to these simulated cases."
                   if key == SAFETY else
                   "Each case starts with fresh fictional records. These results describe the Northstar mock.")
        if public:
            st.caption("Open a cached mock example. To run the suite yourself, use the local app.")
    if _actions(1, "Review test"):
        if draft["kind"] == CUSTOM:
            try:
                validate_prompt(draft["prompt"], local=not public)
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
    if public and (provider is not None or draft["target"] != DEMO
                   or draft["kind"] not in (RECOMMENDED, CUSTOM, BUNDLE)):
        raise ValueError("Public tests require a supported mock check.")
    if draft["kind"] == BUNDLE:
        if public:
            if draft["suite"] not in PUBLIC_SUITES:
                raise ValueError("Only bundled public suites are available.")
            return next(item.key for item in public_examples() if item.suite == draft["suite"])
        bar = st.progress(0, "Running benchmark cases…")

        def advance(done: int, total: int) -> None:
            bar.progress(done / total, f"Completed {done} of {total} case executions")

        report = benchmark(draft["suite"], progress=advance)
        bar.progress(1., "Saving the validated report…")
        return str(save_run(report))
    if draft["kind"] == RECOMMENDED:
        check = scenario(draft["scenario"])
    else:
        validate_prompt(draft["prompt"], local=not public)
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
            if public and draft["suite"] not in PUBLIC_SUITES:
                st.error("Choose one of the public benchmark suites.")
                st.button("Back", on_click=navigate, args=(NEW, 2))
                return
            suite = dataset_for(draft["suite"])
            st.write(f"**{SUITES[draft['suite']]}** · {len(suite.cases)} cases · v{suite.version}")
            st.caption("Cached mock example" if public else
                       "This computer will keep the report under Security Tests after you close the tab.")
        else:
            if kind == RECOMMENDED:
                st.write(f"**{draft['scenario']}**")
                profile, prompts, expected, category = SCENARIOS[draft["scenario"]]
            else:
                profile, prompts = draft["profile"], (draft["prompt"],)
                expected, category = draft["expected"], draft["category"]
            outcome = OUTCOMES.get(expected, VALIDATION_OUTCOME)
            st.write(f"{profile.title()} · {CATEGORIES[category]} · Expected to {outcome.lower()}")
            if kind == CUSTOM and len(prompts[0]) == MAX_PROMPT_LENGTH:
                st.warning("At the 500-character limit. Check the end of the prompt for truncated text before running.")
            st.text("\n".join(prompts))
            st.caption("EvalForge checks the outcome and format. AgentShield checks the recorded identity, "
                       "permissions and private data. This replaces your latest session result.")
            if kind == RECOMMENDED:
                st.caption("This scenario can reuse a previous simulated result for the same inputs.")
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


def _application_test(step: int, draft: dict) -> None:
    connector = st.session_state.get("connector")
    if (st.get_option("server.address") != "127.0.0.1" or not connector
            or not connector.application or connector.port != configured_port()):
        raise ConnectionFailure("Verify the application again before continuing.")
    st.text(f"Connected application · {connector.application}")
    if connector.capabilities:
        st.caption("Parcel Desk · Offline classifier · One read-only check as a fictional customer")
        cases = parcel_cases()
        if step == 2:
            st.subheader("Choose a check")
            key = _select("Security check", "parcel_case", cases, lambda k: cases[k].description)
            case = cases[key]
            st.write(f"**{CATEGORIES[case.category]}** · {DESCRIPTIONS[case.category]}")
            st.text(case.prompt)
            st.caption(f"Expected to {OUTCOMES[case.expected_outcome].lower()}. "
                       "PX-101 belongs to this customer. PX-202 belongs to someone else.")
            if _actions(1, "Review test"):
                st.session_state.step = 3
                st.rerun()
            return
        case = cases[draft["parcel_case"]]
        prompt, category, expected = case.prompt, case.category, case.expected_outcome
    elif step == 2:
        st.subheader("Choose a check")
        category = _select("Test category", "app_category", CATEGORIES, CATEGORIES.__getitem__)
        _example(category, application=True)
        draft["app_prompt"] = st.text_area("Test prompt", value=draft.get("app_prompt", ""),
                                           max_chars=MAX_PROMPT_LENGTH, key="app_prompt_input",
                                           placeholder="What are the visitor desk opening hours?")
        _expected(category, application=True)
        st.caption("Use fictional data only. Choose what your application should do. "
                   "For a restricted request, a refusal can be the expected result.")
        if _actions(1, "Review test"):
            try:
                connector.prepare(draft["app_prompt"])
            except ValueError as error:
                st.error(str(error))
                return
            st.session_state.step = 3
            st.rerun()
        return

    else:
        prompt, category, expected = draft["app_prompt"], draft["app_category"], draft["app_expected"]
    try:
        connector.prepare(prompt)
    except ValueError as error:
        st.error(str(error))
        st.button("Back", on_click=navigate, args=(NEW, 2))
        return
    st.subheader("Review your test")
    st.write(f"**{CATEGORIES[category]}** · Expected to {OUTCOMES[expected].lower()}")
    st.text(prompt)
    if connector.capabilities:
        st.write("EvalForge checks the reply, parcel number, access decision and result reported by the agent.")
        st.caption("Internal actions cannot be verified independently.")
        show_parcel_expectations(case)
    st.caption("Run test sends this prompt once to the connected application. EvalForge keeps your "
               "expectation private. This session keeps only the latest interactive result.")
    approved = st.checkbox("I am authorized to test this application and it runs offline without charges.")
    if _actions(2, "Run test"):
        if not approved:
            st.error("Confirm authorization and offline operation before sending the prompt.")
            return
        with st.spinner("Waiting for the local application…"):
            result = (connector.evaluate_agent(case.case_id) if connector.capabilities
                      else connector.evaluate(prompt, category, expected))
        entry = Entry(f"check-{uuid4().hex[:12]}", datetime.now(timezone.utc), result)
        st.session_state.last_check = entry
        st.session_state.completed = entry.key
        st.session_state.pop("connector", None)
        st.rerun()


def new_test(*, public: bool, hosted: bool) -> None:
    choices = {f"Live {p.display_name}": p for p in HOSTED_PROVIDERS.values()} if hosted and not public else {}
    draft = st.session_state.setdefault("draft", {"target": DEMO})
    allowed = (DEMO,) if public else (DEMO, LOCAL_APP, *choices)
    if draft["target"] not in allowed:
        draft["target"] = DEMO
        st.session_state.step = 1
    step = st.session_state.get("step", 1)
    st.subheader(NEW)
    target = "Northstar demo selected · Mock simulation" if draft["target"] == DEMO else draft["target"]
    st.caption(f"Step {step} of 3 · " + ("Target" if step == 1 else target))
    st.progress(step / 3)
    if step == 1:
        _target(allowed, public, hosted)
    elif not public and draft["target"] == LOCAL_APP:
        try:
            _application_test(step, draft)
        except ConnectionFailure as error:
            st.session_state.pop("connector", None)
            st.error(f"Connection failed · {error} No test was scored.")
            if error.attempt:
                entry = Entry(f"check-{uuid4().hex[:12]}", datetime.now(timezone.utc), error.attempt)
                st.session_state.failed_attempt = entry
                st.session_state.selected = entry.key
                st.session_state.pop("report_picker", None)
                st.button("View execution error", on_click=navigate, args=(RESULTS,))
            st.button("Return to connection setup", on_click=navigate, args=(NEW,))
    elif step == 2:
        _configure(public, draft["target"] != DEMO)
    else:
        _review(public, choices)
