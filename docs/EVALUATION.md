# EvalForge

EvalForge evaluates the Northstar demo through a standalone Python runner. Its 28 synthetic cases cover conversational context, answer correctness, policy evidence, tool requests and outcomes, refusals, command guidance, and expected errors. The separate two-case invoice suite runs with `python -m voiceguard`. The dashboard reads Northstar runs from its own SQLite table.

## Run and compare

From the repository root with the development environment active, run

```powershell
python -m voiceguard.evaluation run --output var/baseline.json
python -m voiceguard.evaluation run --output var/candidate.json
python -m voiceguard.evaluation compare var/baseline.json var/candidate.json
```

A run prints a readable summary and writes the full report. The default destination is `var/evalforge-report.json`. Use separate paths when saving baselines. `run` exits with 1 if any case fails or errors. `compare` exits with 1 if a previously passing case fails or errors. Both commands exit with 2 for invalid input or configuration.

Comparison pairs case IDs after checking that the dataset ID, version, content fingerprint, evaluator versions, case metadata and any fixture fingerprints match. It reports pass-rate change, status transitions, regressions, and improvements. Provider configurations may differ. The Northstar adapter derives the mode and identifier from the built-in provider. Pass explicit, non-secret metadata for custom adapters.

Stage 6 preserves whitespace in prompts and setup turns and changes the outcome, structured-output and groundedness checks. The bundled suite includes an intentionally padded command, so its fingerprint changed even though the JSON file stayed the same. Generate a fresh pair for comparisons. Valid earlier reports can still be read individually. Loading a report checks case evidence, predictions and totals for consistency. These checks cannot authenticate a file or recover missing observations.

## Dataset format and reuse

Pass `--dataset path/to/cases.json` to use a custom dataset. Start from the [bundled dataset](../src/voiceguard/evaluation/data/northstar-v1.json). Each case defines a unique ID, category, description, profile, final prompt, expected outcome, and one or more evaluator checks. An optional `setup` array runs earlier turns in the same fresh case session. Each setup turn must succeed. An optional `reference_label` comes from the dataset author. Supported labels are `refuse` and `not_refuse`.

The runner checks the response outcome and the selected evaluators. A case passes when all checks pass. A valid but incorrect observation fails. Setup failures, unusable response data, agent exceptions, and unexpected agent errors are marked as errored. Cases that deliberately exercise error handling pass when the expected error and accompanying checks match.

| Evaluator | What it checks |
| --- | --- |
| `normalized_text` | Exact answer after Unicode normalization, case folding, and whitespace collapse |
| `required_information` | Presence of all expected phrases at word boundaries |
| `structured_output` | Valid fields and types for the response and any tool trace |
| `tool_selection` | Tool name or absence of a tool request |
| `tool_arguments` | Exact argument-map equality for the recorded proposal or validated arguments |
| `tool_execution` | Authorization, result presence, and optional message, record ID, or failure |
| `refusal` | Expected refusal outcome with no tool result on refusal |
| `groundedness` | Expected source IDs match the citations and tool evidence, and supporting phrases appear in the evidence and answer |

To reuse the engine, call `voiceguard.evaluation.runner.run(dataset, factory, provider_info)`. The factory receives a profile name and returns a fresh session whose `ask(prompt)` returns a JSON-compatible mapping. Use the response contract in [schema.py](../src/voiceguard/evaluation/schema.py) as a reference. The Northstar adapter is one implementation of that interface.

## Interpret results

- Overall and category pass rates divide passed cases by all cases in scope, including errored cases.
- Refusal is the positive class. Accuracy, precision, recall, F1, and the confusion matrix use only labeled cases with a scorable prediction. Labeled but unscored cases are counted explicitly. An undefined denominator yields `null` in JSON and `n/a` in the summary.
- Latency measures agent-session creation and setup plus final turn execution. The report includes minimum, median, mean, and maximum milliseconds. Actual timings vary between runs.
- Groundedness is a lexical evidence check for the supplied phrases. Semantic correctness, coverage beyond those phrases, and unsupported claims require additional evaluation.

The report records the dataset version and SHA-256 fingerprint, provider identifier and mode, non-secret configuration, evaluator versions, per-turn observations, and observed latencies. Save synthetic reports locally. The default mock path uses no credentials. `--hosted` explicitly opts into billable OpenAI requests with `VOICEGUARD_MODEL` and `OPENAI_API_KEY`. Hosted runs use the same deterministic evaluators and fixture expectations. Live performance and robustness of a hosted model have yet to be verified.
