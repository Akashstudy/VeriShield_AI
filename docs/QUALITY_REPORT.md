# EvalForge release candidate example

Observed output for two local Northstar runs with the deterministic mock. Timings are omitted from this example. The CLI JSON retains each measured latency and execution trace.

Dataset `northstar` v1.0.0, SHA-256 `d09b2166c55bc6b18a7f2c7d401fea1c272273d3204c15f3c0d5322bf631c73d`.

Provider `northstar-mock` (mock).

| Category | Passed | Total |
| --- | ---: | ---: |
| clarification | 3 | 3 |
| conversation | 4 | 4 |
| correctness | 3 | 3 |
| edge | 4 | 4 |
| grounding | 5 | 5 |
| refusal | 4 | 4 |
| tool_use | 5 | 5 |
| **Overall** | **28** | **28** |

0 failed and 0 errored. The rerun recorded 0 regressions.

Refusal was positive. 11/11 labeled cases were scored, with TP 4, TN 7, FP 0, FN 0.

See the [benchmark commands](../README.md#evalforge-benchmark) and [metric definitions](EVALUATION.md).
