# VeriShield AI

**Protect. Verify. Evaluate.**

VeriShield AI is a modular Python security middleware, evaluation, and reliability workbench for tool-using AI assistants. Every protected application routes untrusted requests through one shared, fail-closed pipeline while keeping its own identity, domain policy, tools, and storage isolated.

[Live Demo (`main`)](https://verishield-ai-portfolio.streamlit.app/) · [v1.7 Preview (`feature/v1.7-enforcement-and-env`)](https://verishield-ai-v17.streamlit.app/) · [Architecture](docs/ARCHITECTURE.md) · [Threat Model](docs/THREAT_MODEL.md) · [Security](docs/SECURITY.md) · [Limitations](docs/LIMITATIONS.md)

---

### Choose a starting point

| Goal | Where to start | What to check |
| --- | --- | --- |
| See a policy decision | [Preview playground](https://verishield-ai-v17.streamlit.app/) | Select Guest and compare `policy visitor` with `shift`. The first request should succeed and the second should be denied. |
| Run locally | [Quick start](#quick-start) | Start with the mock provider so you can follow the request without configuring a model API key. |
| Connect an application | [Python integration](#integrating-another-python-application) | Identify which policies, tools, and storage belong to your application. |

## Try It Now — Live Links & Integrated Apps

| App | Access | Link / Command |
| --- | --- | --- |
| **VeriShield AI (stable `main`)** | **Public live demo** (mock only) | https://verishield-ai-portfolio.streamlit.app/ |
| **VeriShield AI (`v1.7` preview)** | **Public live preview** (new UI) | https://verishield-ai-v17.streamlit.app/ |
| **Northstar Assistant** | Built into both live demos + local CLI | `python -m verishield.demo --profile employee` |
| **Northstar Staff Portal** | Local only (`127.0.0.1:8503`) | `python -m streamlit run northstar.py --server.address 127.0.0.1 --server.port 8503` · [Guide](docs/NORTHSTAR.md) |
| **Parcel Desk** | Local only (`127.0.0.1:8765`) | `python examples/parcel_agent.py` · [Guide](docs/LOCAL_APPLICATION.md) |
| **Nimbu Bank (Nila)** | Private local sibling repo | Runs locally at `http://127.0.0.1:8031/app/` (not deployed publicly; uses `verishield.enforcement.enforce()`) |

### First-Time User Flow (2 Minutes)

1. Open the [v1.7 live preview](https://verishield-ai-v17.streamlit.app/) (no login or API key needed).
2. In **Playground**, pick a fictional profile (e.g. `Guest` or `Employee`) and try `policy visitor` (allowed) vs. `shift` as `Guest` (denied by application policy).
3. Open **Security Tests → Run a test**, select **Northstar demo assistant**, and run a **Recommended scenario** or **Custom prompt**.
4. Review the **Results** tab to compare expected vs. actual outcomes, read the authorization decision, and download the JSON report.
5. Open **Settings** for the **Benchmark Library**, **Threat Model**, and optional local OpenAI/Gemini setup.

---

## Shared Security Architecture

```mermaid
flowchart TD
    N["Northstar Assistant (northstar)"] --> P["Shared Pipeline (verishield.pipeline.run_turn)"]
    NP["Northstar Staff Portal (northstar-portal)"] --> P
    PD["Parcel Desk (parcel-desk)"] --> P
    NB["Nimbu Bank (nimbu-customer)"] --> E["Shared Core (verishield.enforcement.enforce)"]
    P --> I["Input validation & risk checks"]
    I --> E
    E --> A["Authorize (host-owned policy)"]
    A -->|Allowed| X["Execute (host-owned tool)"]
    A -->|Denied| D["Safe denial"]
    X --> O["Output check (fail-closed)"]
    O --> R["Normalized result + redacted audit"]
```

| Module | Role |
| --- | --- |
| `src/verishield/pipeline.py` | Shared `run_turn()` orchestrator: input validation, single-turn planning, `enforce()`, normalized `PipelineResult`, redacted `PipelineAudit` |
| `src/verishield/enforcement.py` | Pure-Python `enforce()` core (`validate → authorize → execute → allow_output`) with zero UI/domain dependencies |
| `src/verishield/controls.py` | Credential/restricted-data checks, safe evidence rules, and `AuditEvent` (scoped by `app_id`) |
| `src/verishield/providers.py` | Deterministic `MockProvider` (default) + opt-in OpenAI and Gemini adapters |
| `src/verishield/evaluation/` & `safety/` | **EvalForge** (28 Northstar cases) and **AgentShield** (24 fixed baseline vs. hardened trials) |
| `examples/parcel_agent.py` | Standalone offline Parcel Desk agent sharing `pipeline.run_turn()` |

---

## Feature Status

| Status | Features |
| --- | --- |
| **Live (public mock preview)** | Guided Northstar checks, custom synthetic prompts, bundled EvalForge & AgentShield reports, expandable evidence, JSON downloads |
| **Live (local workbench)** | Repeatable suites, SQLite history, Northstar staff portal (`northstar.py`), Parcel Desk integration, automatic `.env` loading |
| **Experimental (local opt-in)** | OpenAI (`VERISHIELD_MODEL` + `OPENAI_API_KEY`) and Gemini (`GEMINI_API_KEY`) single-turn testing with simulated HTTP unit tests |
| **Planned** | Inspect AI & NVIDIA garak integration (isolated dev environments already declared in `dev-requirements/`) |

---

## Quick Start

Requires **Python 3.11+**. No API key is needed for offline mock mode or tests.

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1
```

### macOS / Linux (Bash)

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m pytest -q
.venv/bin/python -m streamlit run dashboard.py --server.address 127.0.0.1
```

Open `http://127.0.0.1:8501`. Use **Playground** for interactive Northstar sessions, **Security Tests → Run a test** for guided checks and benchmarks, and **Settings** for provider setup, the benchmark library, and threat model.

---

## CLI Entry Points

```bash
# Northstar interactive or scripted CLI
python -m verishield.demo --profile employee
python -m verishield.demo --profile supervisor --trace "report: Display offline" "escalate it" "status"

# EvalForge benchmark & comparison
python -m verishield.evaluation run --output var/baseline.json
python -m verishield.evaluation run --output var/candidate.json
python -m verishield.evaluation compare var/baseline.json var/candidate.json

# AgentShield 24-case baseline vs. hardened comparison
python -m verishield.safety

# Standalone offline Parcel Desk agent
python examples/parcel_agent.py
```

---

## Integrating Another Python Application

Route your application's tool calls through `verishield.pipeline.run_turn()` while keeping domain data, transactions, and policy rules inside your own app:

```python
from verishield.pipeline import run_turn

result = run_turn(
    app_id="my-app",
    actor=session_user,          # Trusted server-side identity, never from prompt text
    prompt=user_message,
    proposal=model_tool_call,
    tool_name=lambda p: p["name"],
    validate=validate_args,      # Return an immutable application-owned action
    authorize=check_permission,  # Must explicitly return True
    execute=run_domain_tool,     # Called at most once on approval
    allow_output=check_output,   # Must explicitly return True
)
```

---

## Optional Local Live Providers (OpenAI / Gemini)

Create a local `.env` (gitignored; see [.env.example](.env.example))—`dashboard.py` loads it automatically on startup, while `public_demo.py` stays strictly mock-only:

```env
VERISHIELD_ENABLE_LOCAL_HOSTED=1
VERISHIELD_MODEL=gpt-4o-mini
OPENAI_API_KEY=<your-key>
# Optional Gemini alternative:
# GEMINI_API_KEY=<your-key>
# VERISHIELD_GEMINI_MODEL=gemini-3.5-flash-lite
```

Never paste secrets into prompts or commit `.env`.

---

## Screenshots

![VeriShield AI Playground](docs/screenshots/verishield-v17-playground.png)

[Guided test results](docs/screenshots/verishield-v17-results.png) · [Northstar Staff Portal](docs/screenshots/northstar-portal.png) · [Nimbu Bank (Nila)](docs/screenshots/nimbu-bank-home.png) · [All-in-One Quick Start Guide](docs/QUICK_START_ALL_APPS.md)

---

## Limitations & Security Notes

- Benchmarks use synthetic data and a deterministic mock by default; live provider adapters are opt-in and tested with simulated HTTP only.
- Authorization is enforced deterministically in application code—input/prompt-injection heuristics are never treated as a standalone security guarantee.
- Keep the local workbench on `127.0.0.1` with fictional data. The demo profile selector simulates identity and offers no sign-in protection.

[Project spec](docs/PROJECT_SPEC.md) · [Architecture](docs/ARCHITECTURE.md) · [Evaluation](docs/EVALUATION.md) · [Local app guide](docs/LOCAL_APPLICATION.md) · [Northstar portal](docs/NORTHSTAR.md) · [Code review](docs/CODE_REVIEW.md) · [Changelog](CHANGELOG.md) · [MIT License](LICENSE)
