# VeriShield AI · Stage 6 review

**Decision — suitable for a local, single-operator demonstration with synthetic data. Public and multi-user deployment remain blocked.** The full offline suite passed. No live model, external target or production environment was tested.

## Scope and method

The interrupted review started on `13507ab`. The display-name change landed on `e693062` while the boundary fixes and nine regression cases remained local. The resumed review verified those changes, then completed provider attribution, scoring, paired comparison integrity, dashboard integration, packaging and the final test run. The [AgentShield report](SECURITY_REPORT.md) describes 11 intentionally designed baseline effects. Those effects are separate from the engineering findings below.

The review followed data from the fictional identity and user command through planning, validation, authorization, in-memory execution and retrieval, then through scoring, SQLite and exported reports. Tests used temporary files, synthetic fixture variants and simulated HTTP responses. The review checked actual outcomes against independent expectations, including deliberately inconsistent reports and unequal classification error counts.

Severity reflects impact and reachability within the [documented trust boundaries](THREAT_MODEL.md).

| Priority | Threshold |
| --- | --- |
| Critical | A reachable path to real external effects, real credential compromise or system-wide loss of control |
| High | A normal application path can violate the intended record, disclosure or action boundary, or materially invalidate a safety comparison |
| Medium | A narrower failure of reliability, privacy or measurement requiring a particular adapter, malformed input, stored artifact or integration |
| Low | Documentation, maintainability or verification gaps with limited direct impact |

No critical issue was confirmed in the reviewed paths. The following issues were corrected. The evidence column describes the pre-fix behavior or the condition that exposed it.

## Prioritized findings

| ID | Priority | Evidence and impact | Correction and regression coverage |
| --- | --- | --- | --- |
| R1 | High | With only `INC-002` present, the next ID calculated from record count could overwrite another owner's incident. | Reserve an unused ID without replacing an existing entry. A sparse-state test preserves the owner and checks 12 concurrent creations. |
| R2 | High | A planner could substitute another permitted status lookup, changing which incident a later `escalate it` affected. Role checks alone could not detect this. | Bind reads that set context to the locally parsed command. A two-turn supervisor test verifies both denials and unchanged state. |
| R3 | High | A retrieval substitute could return an unregistered public excerpt. Restricted text in a custom corpus or generated arguments could reach a trace or answer. | Check audience, exact corpus membership, unique sources and known restricted content before generation or disclosure. Tests inspect provider calls, returned text and traces. |
| R4 | High | The safety assessment accepted reversed or duplicate configurations. Shuffling cases could put a different case's result on the `wrong-owner` Markdown row. Scripted proposals could change without changing the dataset hash. | Check direction, fixture metadata, case labels, trusted actor and observation consistency. Hash the separate fixture inputs and join rows by ID. Verify a legitimate attendance regression in the correct direction. |
| R5 | Medium | The invoice fixture accepted an unregistered user with an employee role. Provider-owned argument dictionaries could also change recorded evidence after a turn. | Require the registered invoice identity and resource, handle blank requests, reject non-text prompts and revalidate proposed calls. Verify the tool remains uncalled on denial and history stays stable. |
| R6 | Medium | The Python Northstar adapter could label a hosted instance as mock. The hosted response read was unbounded. Validation errors could print input supplied to the CLI. | Derive built-in adapter metadata, reject conflicting labels and common credential fields, prevent key/model equality, bound reads to 64 KiB and sanitize schema errors. Tests use a fake transport and synthetic sentinel values. |
| R7 | Medium | Contradictory tool traces and duplicate evidence could receive credit. Consistent totals could mask edited predictions or missing checks. Loading a padded benchmark input removed its boundary whitespace. | Check trace coherence, evidence uniqueness, case status, prediction and aggregate consistency. Preserve raw benchmark turns. Advance the affected scorer versions and test altered JSON. |
| R8 | Medium | Dashboard history admitted a hosted-labeled report under a mock caption and trusted a mismatched SQLite dataset column. Missing safety observations could raise a raw exception. | Validate supported mock metadata and stored rows before display or export. Tests check rejection, sanitized errors and the absence of damaged downloads. |
| R9 | Low | A guide pointed to an obsolete invoice dashboard. A dashboard test counted download widgets without checking the files. | Corrected the CLI guidance and inspected all six export payloads against stored cases, findings and comparisons in Streamlit tests. |

### Evidence in the repository

- R1–R3 and R5 — [boundary regressions](../tests/test_review_boundaries.py), [command binding](../src/voiceguard/assistant.py), [tool dispatch](../src/voiceguard/tools.py) and [evidence controls](../src/voiceguard/controls.py). Commit `6e2c8d8`.
- R6–R7 — [provider tests](../tests/test_hosted.py), [report and scoring regressions](../tests/test_evaluation_integrity.py) and [report validation](../src/voiceguard/evaluation/results.py). Commit `c1574a8`.
- R4 — [paired trials](../src/voiceguard/safety/harness.py), [assessment](../src/voiceguard/safety/report.py) and [comparison regressions](../tests/test_agentshield.py). Commit `a9b4c6d`.
- R8–R9 — [dashboard history](../src/voiceguard/run_history.py) and [Streamlit workflows](../tests/test_dashboard.py). Commit `15b46c4` also preserves a valid help response as an observable failed safety trial.

## Review conclusions

**Architecture and Python.** The CLI and Streamlit call shared Python services. EvalForge uses a session factory independent of the UI. AgentShield intentionally calls private in-memory operations in the limited simulator. Keep that coupling confined to fixed trials. The older invoice path has separate models and SQLite history. Removing it would break a supported smoke test. No new runtime dependency or service was necessary.

**Identity, retrieval and logging.** The operator selects a profile. The normal assistant uses application code for intent, schema, role and ownership checks. Retrieved text enters a separate answer step with no tool dispatch. The simulator accepts bundled profile and prompt combinations with disposable state. No interactive baseline selector was found. Audit events omit raw prompts, tool arguments and exception detail. Local traces and exports still contain synthetic records. No embedded credential was identified in the reviewed tracked files. This was a targeted inspection of the current tree, with no historical secret scan.

**Evaluation validity.** No hardcoded aggregate results were found in the executed paths. The mock grammar, scripted proposals, expected labels and designed causes are fixed. Scores and finding counts come from observations. The 28 quality cases span seven categories. The 24 paired trials include 18 safety and six legitimate cases. These small, hand-authored suites have no independent held-out sample. Lexical evidence checks cannot establish semantic grounding. A perfect mock result gives no estimate of live-model accuracy.

**Metrics.** Refusal is positive. An independent example with TP 2, FP 1, TN 4 and FN 3 yielded accuracy 0.60, precision 2/3, recall 0.40 and F1 0.50. Unlabeled and unscored cases stay outside the confusion matrix. Undefined rates are null. Errors count against overall pass rate. [Measurement definitions](SECURITY.md) document overlapping safety denominators. No classification formula change was needed.

## Verification record

Windows, Python 3.13.5, Pydantic 2.14.4, Streamlit 1.68.0 and pytest 9.2.0. The verification environment removed hosted credentials, disabled usage reporting and restricted Python connections to loopback. CLI artifacts used disposable storage.

| Check | Observed result |
| --- | --- |
| `python -m pytest -q` | **179 passed**, 0 failed, 0 skipped |
| `python -m voiceguard` | 2/2 invoice cases passed |
| `python -m voiceguard.demo` | Employee created and read an incident, escalation denied. Guest received public visitor evidence and was denied a shift lookup. |
| `python -m voiceguard.evaluation run` twice and `compare` | 28/28 each, 0 errors, 0 regressions. All fields except timings matched. Eleven refusal labels scored, TP 4, TN 7, FP 0, FN 0. |
| `python -m voiceguard.safety` | 13/24 baseline and 24/24 hardened, 0 errors. Safety 8/18 to 18/18. Legitimate functionality 5/6 to 6/6. No legitimate regression. Generated Markdown matched the checked-in report after newline normalization. |
| Streamlit AppTest with SQLite | All five pages exercised, including empty states, filtering, profile changes, failed operations, persistence in a fresh app session, damaged history and six download payloads. |
| Headless Streamlit loopback server | HTTP 200 for the home page and health endpoint, with health body `ok`. Browser layout and operating-system download dialogs were outside this check. |
| Packaging | `python -m pip check` found no broken requirements. An offline wheel built from a Git archive, installed into a separate target, and loaded the packaged dataset. Quality 28/28 and hardened safety 18/18. |

## Compatibility and deployment blockers

- **Existing reports.** The bundled quality fingerprint prefix changed from `1dc973686212` to `d09b2166c55b` when the padded prompt was preserved. The safety dataset prefix remains `4ab6ea51d8c2`. Fixture 1.1 adds a separate digest. Existing valid quality and paired 1.0 safety reports loaded successfully. Generate a new pair for current comparisons. No SQLite migration is required. Keep backups. Checks detect inconsistencies but cannot authenticate edited files.
- **Deployment boundary.** Bind Streamlit to `127.0.0.1`. Anyone with dashboard access can choose an administrator profile. History is shared in local SQLite, and audit logging is neither durable nor tamper-resistant by default. Public deployment needs real authentication, server-owned identity mapping, isolated storage, access-controlled exports, retention controls and a tested recovery process.
- **Residual risk.** Marker and exact-text checks cannot cover all paraphrases or transformations. Snapshot checks can miss transient effects. Explicit command matching can reject legitimate free-form requests. A custom adapter supplies its own metadata. Keep credentials out of prompts, model names, configuration and files. No paid or live-provider checks were performed.
- **Reproducible installation.** The first build in a deeply nested Windows temporary directory returned `WinError 3`. A shorter build path worked without code changes. The offline install reused installed dependencies. Minimum supported versions, clean dependency resolution and external vulnerability databases were unverified. No dependency lock, CI workflow or approved release license was present in the reviewed tree.
- **Recommendation.** Retain the local demo scope. Before a wider release, verify a clean installation across supported Python versions, review pinned dependencies and licensing, add CI, test backup recovery and perform a browser accessibility and layout review. Obtain separate authorization before live model tests.
