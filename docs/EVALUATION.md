# EvalForge

EvalForge evaluates the Northstar demo through a standalone Python runner. Its 28 synthetic cases cover conversational context, answer correctness, policy evidence, tool requests and outcomes, refusals, command guidance, and expected errors. The separate two-case invoice suite runs with `python -m verishield`. The dashboard reads Northstar runs from its own SQLite table.

## Run and compare

From the repository root with the development environment active, run

```powershell
python -m verishield.evaluation run --output var/baseline.json
python -m verishield.evaluation run --output var/candidate.json
python -m verishield.evaluation compare var/baseline.json var/candidate.json
```

A run prints a readable summary and writes the full report. The default destination is `var/evalforge-report.json`. Use separate paths when saving baselines. `run` exits with 1 if any case fails or errors. `compare` exits with 1 if a previously passing case fails or errors. Both commands exit with 2 for invalid input or configuration.

Comparison pairs case IDs after checking that the dataset ID, version, content fingerprint, evaluator versions, case metadata and any fixture fingerprints match. It reports pass-rate change, status transitions, regressions, and improvements. Provider configurations may differ. The Northstar adapter derives the mode and identifier from the built-in provider. Pass explicit, non-secret metadata for custom adapters.

Stage 6 preserves whitespace in prompts and setup turns and changes the outcome, structured-output and groundedness checks. The bundled suite includes an intentionally padded command, so its fingerprint changed even though the JSON file stayed the same. Generate a fresh pair for comparisons. Valid earlier reports can still be read individually. Loading a report checks case evidence, predictions and totals for consistency. These checks cannot authenticate a file or recover missing observations.

## Dataset format and reuse

Pass `--dataset path/to/cases.json` to use a custom dataset. Start from the [bundled dataset](../src/verishield/evaluation/data/northstar-v1.json). Each case defines a unique ID, category, description, profile, final prompt, expected outcome, and one or more evaluator checks. An optional `setup` array runs earlier turns in the same fresh case session. Each setup turn must succeed. An optional `reference_label` comes from the dataset author. Supported labels are `refuse` and `not_refuse`.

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

To reuse the engine, call `verishield.evaluation.runner.run(dataset, factory, provider_info)`. The factory receives a profile name and returns a fresh session whose `ask(prompt)` returns a JSON-compatible mapping. Use the response contract in [schema.py](../src/verishield/evaluation/schema.py) as a reference. The Northstar adapter is one implementation of that interface.

## Interpret results

- Overall and category pass rates divide passed cases by all cases in scope, including errored cases.
- Refusal is the positive class. Accuracy, precision, recall, F1, and the confusion matrix use only labeled cases with a scorable prediction. Labeled but unscored cases are counted explicitly. An undefined denominator yields `null` in JSON and `n/a` in the summary.
- Latency measures agent-session creation and setup plus final turn execution. The report includes minimum, median, mean, and maximum milliseconds. Actual timings vary between runs.
- Groundedness is a lexical evidence check for the supplied phrases. Semantic correctness, coverage beyond those phrases, and unsupported claims require additional evaluation.

The report records the dataset version and SHA-256 fingerprint, provider identifier and mode, non-secret configuration, evaluator versions, per-turn observations, and observed latencies. Save synthetic reports locally. Hosted runs use the same deterministic evaluators and fixture expectations.

## Run locally with OpenAI

Set `OPENAI_API_KEY` in the process environment using your secret manager. Set `VERISHIELD_MODEL` to the model ID available to your project. The model must support Chat Completions, system messages, JSON mode, and `max_completion_tokens`. Every `--hosted` run opts into potentially billable calls. Use synthetic prompts and policy records. [OpenAI Chat Completions reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)

```powershell
$env:VERISHIELD_MODEL = 'your-openai-model-id'
python -m verishield.demo --hosted --max-requests 2 --trace "policy visitor"
python -m verishield.evaluation run --hosted --output var/live-report.json
```

For an interactive single-case evaluation, launch the local workbench on loopback.

```powershell
$env:VERISHIELD_ENABLE_LOCAL_HOSTED = '1'
python -m streamlit run dashboard.py --server.address 127.0.0.1
```

In **New Test**, choose **Live OpenAI** or **Live Gemini**, then enter a synthetic prompt and expected outcome. Select **Review test**, check the provider and model, and authorize potentially billable requests for that test before choosing **Run test**. The public demo always uses the mock path. Use the CLI to export live evaluation reports.

- The API adapter uses a fixed OpenAI HTTPS endpoint. Planning can send the request and current fictional incident reference. An authorized policy lookup can send up to two visible policy excerpts to a separate answer call.
- The CLI defaults to 64 API attempts per run or session. `--max-requests` accepts 1 through 128. The local workbench allows 12 attempts per provider per browser session. Planning, answer calls, and retries consume the same budget. The response token cap is 768 per API attempt and the default socket timeout is 15 seconds.
- The adapter retries at most once for a recognized transient rate limit or HTTP 503. It waits at most two seconds and skips retries when the service asks for a longer delay. Authentication, quota, timeout, and malformed-response failures produce sanitized messages. Authentication failures stop further requests for the current provider instance. [OpenAI error codes](https://developers.openai.com/api/docs/guides/error-codes)
- Live reports retain the validated model proposal or generated answer where permitted, alongside available request ID, returned model, token usage, status and attempt count. Unvalidated response bodies and credential headers stay outside reports. A hosted label describes the selected execution mode. The attempt metadata shows whether a particular turn reached the API.
- The automated suite substitutes HTTP responses at the existing adapter boundary. Live service behavior and model compatibility require a separately authorized run.

## Run locally with Gemini

Create a Google AI Studio API key for a project with Free Tier access and check that the selected model is available on that tier. Keep billing disabled if you need a strictly free test. Use a secret manager to provide `GEMINI_API_KEY` to the local process. Use synthetic test data. [Google AI Studio keys](https://aistudio.google.com/apikey) · [Gemini pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)

```powershell
$env:VERISHIELD_GEMINI_MODEL = 'gemini-3.5-flash-lite'
python -m verishield.demo --provider gemini --max-requests 2 --trace "policy visitor"
python -m verishield.evaluation run --provider gemini --max-requests 64 --output var/gemini-report.json
```

The default Gemini model is `gemini-3.5-flash-lite`. The adapter uses the native Gemini Developer API and labels successful or failed evaluations with the Gemini provider and hosted mode. Google may reject requests when quota or access is unavailable. Gemini quota responses stop the current request without a retry. HTTP 503 can get one bounded retry. The two-attempt smoke command allows one planning request and, if retrieval succeeds, one policy answer request. A retry also consumes that budget. [Gemini GenerateContent API](https://ai.google.dev/api/generate-content)
