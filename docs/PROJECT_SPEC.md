# VoiceGuard AI — AI Security, Evaluation and Reliability Platform

## Purpose

Build a local lab where an AI Safety Engineer can inspect a tool authorization decision and an AI Evaluation Engineer can reproduce the outcome. Allocate roughly 65% of project effort to safety and 35% to evaluation. These percentages describe engineering priorities. Report safety and task quality separately so a high utility score cannot hide an access violation.

## Stage 1 acceptance criteria

- Install one Python package on a Windows CPU laptop with 8 GB RAM. Run without credentials, a model download or an external service.
- Model the agent, provider, tools, cases, findings and evaluation results with typed interfaces and validated records.
- Use one synthetic invoice and two fixed cases to exercise an allowed lookup and a denied lookup. The denied request must never invoke the tool.
- Check both the decision and the answer against independent expectations. Repeated executions must produce identical case results.
- Save a complete report to SQLite and show the latest saved report in Streamlit. A refresh must never append a run.
- Verify from pytest, the command line and the dashboard.

## Stage 2 acceptance criteria

- Run the fictional Northstar operations assistant as Guest, Employee, Supervisor or Administrator. Bind the identity once in application code. Derive ownership exclusively from that profile.
- Plan one tool request per turn using a deterministic provider or an explicitly selected hosted adapter. Keep hosted tests offline and sanitize failures.
- Support personal shift lookup, attendance confirmation, scoped policy search, incident creation, status and escalation. Validate all arguments with Pydantic before authorization.
- Retain the last successful incident ID for follow-ups and record each response with the available request, validated arguments, authorization, result or failure.
- Retrieve up to two authorized policy excerpts using local term overlap. Use a separate text-only answer step. Preserve source IDs and handle missing evidence.
- Exercise interactive and scripted commands, local state isolation, denied requests, invalid arguments, provider failures and controlled policy inputs. Stop at this stage for review.

## Platform requirements across later releases

**AgentShield (65%)** will cover access control, scoped retrieval, untrusted input handling, data exposure checks and safe mock tool execution. Keep the baseline comparison isolated to synthetic data and side-effect-free tools. Record policy decisions and actionable findings.

**EvalForge (35%)** will run versioned benchmarks against baseline and hardened agents on identical inputs. Track task success, unauthorized actions, false refusals and retrieval quality with explicit denominators and case evidence.

**Shared infrastructure** will supply synthetic business records, lightweight local retrieval for RAG, an optional hosted LLM adapter, reproducible run metadata and comparable reports. Keep the deterministic provider available for every release. Introduce FastAPI only once tested Python interfaces are stable and a separate client needs them.

## Deployment constraints

Use one process and local SQLite for the initial deployment. Keep data synthetic. Run tests before deploying each milestone, record changes, and preserve a runnable checkout for each release tag. Require explicit approval to begin the next stage.
