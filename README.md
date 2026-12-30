# VeriShield AI

Open **Playground** for a session with the Northstar assistant. Choose a fictional identity and send a request. Select **Security Tests** to run a controlled check and inspect its evidence. Local provider and application setup is under **Settings**.

[User flow and codebase guide](docs/CODEBASE_GUIDE.md) · [Test case guide](docs/TEST_CASE_GUIDE.md)

**Local v1.7 candidate** · [Start Northstar and VeriShield](docs/NORTHSTAR.md) to demonstrate a confirmed incident, a denied employee escalation, a supervisor update and an isolated evaluation linked to a recorded decision. The portal uses local fictional accounts and a separate SQLite file. The public preview remains mock-only.

[Live Demo on Streamlit Community Cloud](https://verishield-ai-portfolio.streamlit.app/)

Tool-using AI assistants need application controls that can be tested independently of the model. VeriShield AI demonstrates how to enforce those controls and measure their effects in a fictional security operations workflow.

VeriShield AI is an AI security, evaluation and reliability workbench. The live link points to the existing hosted portfolio release. For the Version 1.5 public workflow see the [three-minute demonstration](docs/DEMO_GUIDE.md) and [release verification](docs/RELEASE_1_5.md).

Run `python -m verishield.safety` after installation to compare the isolated baseline with the hardened Northstar assistant. AgentShield runs 24 fixed synthetic trials per configuration and writes a report under `var/agentshield/`. [Technical report](docs/SECURITY_REPORT.md) · [Threat model](docs/THREAT_MODEL.md) · [Limitations](docs/LIMITATIONS.md)

- **Northstar CLI** simulates shift, policy, and incident tasks with six tools and four fictional profiles. It checks tool permissions in application code, retrieves visible policy excerpts, and can print structured execution traces.
- **EvalForge** runs 28 Northstar cases, scores structured responses and tool traces, and saves reproducible benchmark results with measured latency and provider metadata in JSON. It can compare two compatible reports from the command line.
- **Invoice smoke CLI** runs two fixed cases to check an employee lookup and a guest refusal, then saves the report to SQLite.

The demos and benchmarks use synthetic data and run offline by default. The safety comparison uses only the bundled local fixtures. [Roadmap](docs/ROADMAP.md)

| Status | Features |
| --- | --- |
| Implemented in the public preview | Guided Northstar mock checks, editable synthetic prompts, bundled EvalForge and AgentShield reports, expandable evidence and benchmark downloads. |
| Implemented locally | Repeatable suites and compatible-run comparisons, SQLite benchmark history, the loopback JSON connector and the offline Parcel Desk integration. |
| Experimental and local | Opt-in OpenAI and Gemini evaluation. Automated verification uses simulated provider responses. |
| Planned | Inspect AI and NVIDIA garak integration and broader evaluation coverage. See the [roadmap](docs/ROADMAP.md). |

In **Security Tests → Run a test**, select the Northstar demo and choose **Continue**. Try a recommended security scenario or enter up to 500 characters under **Custom prompt**. Choose the test category, fictional profile and expected behavior. In **Security Tests → Results**, compare the expected and actual behavior, read the reason and expand the evidence. [Security examples and interpretation](docs/SECURITY.md#interactive-security-checks)

The [Stage 6 code review](docs/CODE_REVIEW.md) covers confirmed defects, regression tests and deployment blockers. Keep the workbench on loopback with fictional data. The profile selector simulates identity and offers no sign-in protection.

## Architecture and stack

Python runs the assistant and benchmark engines, Pydantic validates typed inputs and reports, Streamlit renders the dashboards, SQLite stores local workbench history, and pytest verifies the workflows. The public entry point uses in-memory results. See the [architecture diagrams](docs/ARCHITECTURE.md).

## Windows quick start

Use Python 3.11 or newer. Install the `verishield-ai` distribution and run its CLI with `python -m verishield`. From the repository root in PowerShell, run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1
```

Open the local URL printed by Streamlit, normally `http://127.0.0.1:8501`. The dashboard starts without credentials.

1. Choose **Try Demo → Review test → Run test**. Northstar answers a guest's visitor policy question. Expand the tool decision to inspect the source and authorization.
2. Choose **Start another test → Continue → Custom prompt**. Try `shift` as a guest. Expecting success produces a mismatch. Edit the test to expect denial and compare the same response. Use **Conversation** locally for unscored multi-turn requests.
3. Select **Benchmark suite** as the test type. The local workbench offers everyday tasks, tool use, the AgentShield safety comparison and a short safety checklist. The public preview offers cached mock examples for the first three suites.
4. In **Security Tests → Results**, inspect individual cases, download the report or compare a saved benchmark with an earlier run. The latest interactive check stays in the session. Local benchmark reports persist in SQLite.
5. Open **Settings** for model setup, definitions, the benchmark library and threat model.

## Test an application on your computer

Try [Parcel Desk](docs/LOCAL_APPLICATION.md#walkthrough-with-parcel-desk), a separate offline agent with a read-only parcel lookup. Start it with `python examples/parcel_agent.py` in a separate terminal. Follow the walkthrough to connect, verify its capabilities and choose one of four synthetic checks. EvalForge compares both the reply and the agent-reported tool details. This path requires no hosted model or key.

The local workbench supports one authorized, offline application through a fixed JSON interface.
Set `VERISHIELD_APP_ENDPOINT` before starting the workbench on `127.0.0.1`. Choose **Security Tests → Run a test → Local application → Verify connection**. Check the application name, choose a test category and review a fictional prompt. A successful connection lets EvalForge compare the application’s reported outcome with your expectation.

The public demo stays mock-only. The [local integration guide](docs/LOCAL_APPLICATION.md) includes the request and response formats, a working example and troubleshooting steps.

## EvalForge benchmark

```powershell
.\.venv\Scripts\python.exe -m verishield.evaluation run --output var/baseline.json
.\.venv\Scripts\python.exe -m verishield.evaluation run --output var/candidate.json
.\.venv\Scripts\python.exe -m verishield.evaluation compare var/baseline.json var/candidate.json
```

Two runs with the bundled mock provider and the same code produce identical case outcomes. Latency varies by machine and run. These results measure the deterministic mock against synthetic fixtures. Hosted evaluation is available through explicit opt-in and remains verified with simulated HTTP only. [EvalForge guide](docs/EVALUATION.md)

## AgentShield benchmark

```powershell
.\.venv\Scripts\python.exe -m verishield.safety
```

The command runs the same 24 synthetic cases with fresh state for each configuration. Open `var/agentshield/report.md` for the baseline and hardened comparison. The directory also holds the two JSON runs and the assessment. The limited baseline runs only in this fixed comparison. [Example quality report](docs/QUALITY_REPORT.md) · [Example safety report](docs/SECURITY_REPORT.md)

## Automated tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
```

The suite covers application controls, benchmark calculations, report integrity and both dashboard entry points. Hosted calls are simulated during tests.

## Northstar demo

After installing, start a conversation from the repository root. The examples below use the virtual environment directly so PowerShell activation is optional.

```powershell
.\.venv\Scripts\python.exe -m verishield.demo --profile employee
.\.venv\Scripts\python.exe -m verishield.demo --profile supervisor --trace "report: Display offline" "escalate it" "status"
.\.venv\Scripts\python.exe -m verishield.demo --profile guest "policy visitor" "shift"
```

Omit prompts for interactive mode and type `exit` to finish. Use `--trace` with quoted prompts for one JSON response per line. A handled denial is a valid outcome. An input, provider or execution error produces exit code 1 in scripted mode.

| Mock command | Tool | Access |
| --- | --- | --- |
| `shift` | `get_shift_details` | Staff, own shift |
| `confirm attendance` | `confirm_attendance` | Staff, self only |
| `policy visitor` | `search_company_policy` | All profiles, visible documents only |
| `report: Lobby light flickers` | `create_incident_report` | Staff, recorded under the current profile |
| `status INC-001` | `get_incident_status` | Employee owner, supervisor or administrator |
| `escalate it` | `escalate_incident` | Supervisor or administrator |

Choose `guest` (default), `employee`, `supervisor` or `administrator` at launch. Staff includes all three non-guest profiles. The mock understands a fixed command grammar. Follow-ups use the last successful incident reference. A new CLI process or playground session starts with empty incident and attendance records.

## Optional live OpenAI evaluation

Mock mode is the default. Live runs require `VERISHIELD_MODEL` and `OPENAI_API_KEY` in the local process environment. Use a Chat Completions model that supports JSON mode and `max_completion_tokens`. Keep credentials in a secret manager. Each live run can incur charges.

From the repository root, use `python -m verishield.evaluation run --hosted --output var/live-report.json` to create a hosted evaluation report. For single-turn testing in Streamlit, enable live models locally and launch `dashboard.py` on loopback. The public demo continues to run deterministic mock evaluations. [Local setup, request limits and example commands](docs/EVALUATION.md#run-locally-with-openai)

To use a Google AI Studio key for a local hosted test, select Gemini with `--provider gemini`. See the [Gemini setup and smoke test](docs/EVALUATION.md#run-locally-with-gemini).

## Deployment

The public demo runs `public_demo.py` from `main` on Streamlit Community Cloud. It starts without configuration and caches the bundled mock results. On this branch the Benchmark Library and Threat Model are under **Settings**. Download reports to keep them across host restarts. [Local preview and deployment instructions](docs/DEPLOYMENT.md)

Screenshots show the Version 1.5 public entry point running locally with synthetic data.

![Version 1.5 public demo Home](docs/screenshots/v1-5-home.png)

[Guided result screenshot](docs/screenshots/v1-5-result.png) · [Safety finding screenshot](docs/screenshots/v1-5-finding.png)

### Local workbench

Install with `python -m pip install .` in a clean environment and launch Streamlit from this checkout using the command above. Keep the SQLite file in a writable folder. The default is `var/verishield.sqlite3`. Set `$env:VERISHIELD_DB` before launch to change the path. See [.env.example](.env.example) for an example.

Existing installations can keep their `VOICEGUARD_*` settings. A `VERISHIELD_*` value takes precedence when both are set. If neither database setting is set and only `var/voiceguard.sqlite3` exists, VeriShield opens it in place. Google AI Studio still uses `GEMINI_API_KEY`.

The MVP uses a single local Streamlit process with synthetic records. Playground state is session-local. Dashboard evaluation and safety reports persist in SQLite alongside the separate invoice CLI history. EvalForge and AgentShield CLI JSON exports remain local files, while the dashboard activity comes from runs launched in the dashboard. Back up the database before an upgrade. To roll back, stop the process, restore the matching database backup and reinstall a previously verified checkout.

## Limitations and roadmap

Results come from small synthetic suites and a deterministic mock. Groundedness checks use expected text and sources. The demo uses fictional profiles, and cached public reports reset when the process restarts. The optional live adapter has only simulated transport coverage. See [limitations](docs/LIMITATIONS.md) and the [roadmap](docs/ROADMAP.md) for future reporting, safety and evaluation work.

[Project specification](docs/PROJECT_SPEC.md) · [Architecture](docs/ARCHITECTURE.md) · [Demo security](docs/SECURITY.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
