# Changelog

## 1.6.0rc1 — Local Northstar workflow

- Added opt-in Gemini planning for fictional attendance requests. Northstar checks the proposal, requires confirmation before saving, and records hosted provenance for both stages.

- Added a staff portal with local fictional accounts, private session chat, shared SQLite records and confirmed writes. The portal and fixture assistant share the Northstar authorization gate.
- Added local security activity and explicitly linked EvalForge trials for incident creation, employee denial and supervisor escalation. Each trial checks persisted state in an isolated database. Existing dashboard benchmarks retain their original format.
- Added the optional portal dependency and [setup, demonstration and recovery guide](docs/NORTHSTAR.md).

## 1.5.0 — Portfolio release candidate

- Prepared the mock-only guided demo for portfolio review. Added current screenshots, a three-minute walkthrough, and release verification and rollback instructions. Local provider, connector and benchmark workflows remain available through the workbench.

- Hardened guided prompt handling and public mock execution. Limited dataset work, checked incident tool arguments more closely and rechecked stored benchmark evidence against matching bundled cases. See [T8 verification](docs/T8_VERIFICATION.md).
- Fixed intermittent connection aborts when the local Parcel Desk example rejected a request on Windows.

- Improved Results & Reports with run identifiers, clearer outcomes and next steps, and evidence-backed explanations of simulated security findings. Existing benchmark downloads retain their formats.

- Added Parcel Desk, an independent offline reference agent with four guided checks for replies, parcel ownership, role claims and invalid IDs. Local reports separate agent-reported tool details from independently observable evidence. Public execution remains mock-only.

- Added a reusable synthetic safety checklist, offline dataset validation, auditable benchmark run metadata and case-level comparisons between compatible saved runs.

- Added guided security examples and evidence-based explanations for Northstar and local application checks. Reports include the expectation, observed outcome, execution errors, limitations and investigation steps.

- Added a local-only JSON connector for one authorized offline application. New Test verifies readiness before each prompt and separates connection errors from EvalForge results.

- Reorganized both Streamlit entry points into Home, New Test, Results & Reports and Help & Integration. Added guided reviews, session-only check results, report-specific downloads and clearer evidence for the paired mock comparison. The development interface has not been deployed.

- Renamed the Python package and CLI to `verishield`, the distribution to `verishield-ai`, and local settings to `VERISHIELD_*`. Existing local settings and SQLite history remain readable.

- Added an opt-in Google AI Studio Gemini adapter for the local CLI and Playground, with the existing request budgets and offline tests.

- Added opt-in live OpenAI evaluations to the local Playground and bounded API attempts on the hosted CLI paths. Live observations include sanitized request metadata and distinguish provider failures from evaluation mismatches.

- Added editable custom prompts to the public and local Playground. Each submission runs one isolated EvalForge mock case and shows the selected input category separately from the observed outcome.

- Serve prepared evaluation, safety and benchmark exports without rerunning the dashboard on a download click.
- Offer all six evaluation and safety exports together in one ZIP download.

## v0.1.0

- Deployed the synthetic portfolio demo to [Streamlit Community Cloud](https://verishield-ai-portfolio.streamlit.app/). Verified Linux startup, the live benchmarks, and all seven dashboard pages.
- Added the Benchmark Library and Threat Model views, including a downloadable Northstar dataset and a safe error for missing documentation.
- Configured an editable installation for the Community Cloud checkout and documented the verified host runtime and storage limits.

## v0.1.0-rc.1

### Portfolio release candidate

- Added a separate mock-only Streamlit entry point with fixed hardened scenarios, bounded process-local caching and no database or credential configuration.
- Prepared Community Cloud deployment instructions, pinned direct dependencies and included reproducible benchmark examples.
- Added public-dashboard coverage for network, SQLite, scenario and report boundaries.

### Stage 6 — Code review, security audit and testing

- Bound incident reads to explicit commands, protected existing records during creation, checked invoice identity and screened retrieved evidence and generated arguments against the active policy corpus.
- Bound EvalForge provider labels to known adapters, preserved benchmark input whitespace, validated trace and report consistency, and sanitized validation errors.
- Added AgentShield fixture fingerprints and direction checks. Reports now match rows by case ID. Valid legacy pairs remain readable. Generate both runs again before comparing across evaluator changes.
- Restricted dashboard history to supported mock runs and tested session isolation, corrupt history and all six report exports. See the [review and verification record](docs/CODE_REVIEW.md).

### Stage 5 — Integrated dashboard

- Added Overview, AI Playground, Evaluations, Safety Lab, and Reports to the offline Streamlit workbench.
- Persisted evaluation runs and paired safety comparisons in SQLite, with case inspection and JSON, CSV, and Markdown exports.

### Stage 4 — AgentShield

- Bound writes to explicit Northstar commands, tightened authorization and synthetic disclosure checks, and added minimized audit events.
- Added 24 paired offline cases, evidence-based demonstration findings, mitigation comparisons, regression tests and a technical report.
- Documented trust boundaries, OWASP and MITRE mappings, metric definitions and scope limits.

- Clarified the implemented demo and benchmark scope, planned release gates, engineering instructions, and development credit.

### Stage 3 — EvalForge

- Added a standalone evaluation harness with a 28-case Northstar dataset and eight deterministic evaluators.
- Added JSON reports with response and tool traces, category pass rates, labeled refusal metrics, basic latency statistics, and run metadata.
- Added a CLI to run benchmarks or compare compatible reports and flag case-level regressions.

### Stage 2 — Shared agent infrastructure

- Added a Northstar operations CLI with deterministic planning, incident follow-ups and structured traces.
- Added four fixed demo profiles, six local tools, role and ownership checks, and scoped lexical retrieval over fictional policies.
- Added an optional hosted adapter with separate planning and policy prompts. Verified the HTTP contract using simulated responses only.

### Stage 1 — Foundation

- Added typed agent, provider and tool contracts with deterministic invoice fixtures.
- Added authorization checks, two-case evaluation, SQLite reports, a local dashboard and smoke tests.
