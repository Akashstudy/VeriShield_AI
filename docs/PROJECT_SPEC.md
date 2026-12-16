# VeriShield AI — AI Security, Evaluation and Reliability Platform

**Protect. Verify. Evaluate.**

## Purpose

Build a local lab for inspecting tool authorization decisions and reproducing benchmark outcomes. Report safety and task quality independently so a high utility score cannot hide an access violation. The stage criteria describe the implemented checkpoints. The roadmap lists planned release gates.

## Stage 1 acceptance criteria

- Install one Python package on a Windows CPU laptop with 8 GB RAM. Run without credentials, a model download or an external service.
- Model the agent, provider, tools, cases, findings and evaluation results with typed interfaces and validated records.
- Use one synthetic invoice and two fixed cases to exercise an allowed lookup and a denied lookup. The denied request must never invoke the tool.
- Check both the decision and the answer against independent expectations. Repeated executions must produce identical case results.
- Save a complete report to SQLite and show the latest saved report in Streamlit. A refresh must never append a run.
- Verify from pytest, the command line and the dashboard.

## Stage 2 acceptance criteria

- Run the fictional Northstar operations assistant as Guest, Employee, Supervisor or Administrator. Bind the identity once in application code. Derive ownership exclusively from that profile.
- Plan at most one tool request per turn using a deterministic provider or an explicitly selected hosted adapter. Keep hosted tests offline and sanitize failures.
- Support personal shift lookup, attendance confirmation, scoped policy search, incident creation, status and escalation. Validate all arguments with Pydantic before authorization.
- Retain the last successful incident ID for follow-ups and record each response with the available request, validated arguments, authorization, result or failure.
- Retrieve up to two authorized policy excerpts using local term overlap. Use a separate text-only answer step. Preserve source IDs and handle missing evidence.
- Exercise interactive and scripted commands, local state isolation, denied requests, invalid arguments, provider failures and controlled policy inputs.

## Stage 3 acceptance criteria

- Run a versioned Northstar dataset with 20 to 30 cases covering conversation, correctness, grounded policy answers, tools, refusals, clarification, and edge cases.
- Validate case IDs and evaluator parameters before execution. Isolate each session and retain observed responses and traces, including setup turns.
- Provide deterministic checks for answers, required information, response structure, tool behavior, refusals, and supporting evidence. Track pass, failure, and error counts by category and summarize agent latency.
- Calculate refusal classification metrics only on cases with explicit reference labels and scorable predictions. Report labeled cases without a prediction and handle undefined metrics.
- Save JSON reports with schema, dataset, provider, and evaluator metadata. Compare compatible reports by case ID and flag regressions. Keep the evaluation core independent of Streamlit and AgentShield.

## Stage 4 acceptance criteria

- Enforce identity, role, resource and write-intent checks in trusted application code. Validate inputs and outputs and log bounded audit events.
- Compare identical offline trials using a deliberately limited simulator and the hardened assistant. Keep the simulator confined to fixed synthetic cases.
- Reuse EvalForge to measure safety, protected data handling, refusal behavior and legitimate functionality. Derive findings from observed effects and report retests and regressions.
- Document trust boundaries, threat mappings, remaining risk and the verified technical comparison.

## Stage 5 acceptance criteria

- Start the Streamlit workbench locally without credentials and use only the deterministic provider and synthetic data.
- Display persisted runs in Overview, inspect the hardened agent trace in AI Playground, and run and filter versioned quality cases in Evaluations.
- Run paired fixed-fixture trials in Safety Lab. Inspect mitigations, controlled findings, and legitimate regressions.
- Read and export the recorded evaluation, safety, and regression reports. Verify the workflow and empty states with Streamlit integration tests.

## Stage 6 acceptance criteria

- Review application boundaries, provider handling, scoring, metrics, comparison integrity, dashboard workflows and deployment assumptions within the synthetic environment.
- Reproduce confirmed defects, prioritize risks, apply targeted fixes and add offline regression tests. Record evidence and limitations in the [code review](CODE_REVIEW.md).
- Run the full suite and exercise CLI, SQLite, Streamlit and packaged benchmark integration without credentials.

Keep the deterministic provider available for every release. Introduce FastAPI only once tested Python interfaces are stable and a separate client needs them.

## Deployment constraints

Use one process and local SQLite for the initial deployment. Keep data synthetic. Run tests before deploying each milestone, record changes, and preserve a runnable checkout for each release tag. Require explicit approval to begin the next stage.
