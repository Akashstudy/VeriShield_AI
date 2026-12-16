# Release roadmap

Stages 1 through 3 are untagged development checkpoints. Stage 1 delivered the two-case invoice benchmark, SQLite persistence, and Streamlit viewer. Stage 2 delivered the Northstar CLI, six synthetic tools, and scoped policy retrieval. Stage 3 delivered the independent EvalForge harness, 28-case dataset, JSON reports, and run comparisons. Hosted verification used simulated HTTP responses.

Stage 4 added application-level controls, audit events and 24 paired AgentShield cases with a reproducible [technical report](SECURITY_REPORT.md). Stage 5 integrated the offline Streamlit MVP, persistent run history, and exports. Stage 6 reviewed the controls and report integrity. Stage 7 prepared the portfolio candidate. Stage 7B published the [mock-only public demo](https://verishield-ai-portfolio.streamlit.app/) on Community Cloud. The following milestones describe release acceptance gates.

| Milestone | Acceptance gate |
| --- | --- |
| v0.1.0 — Functional MVP | Run a versioned suite with mock tools and lightweight RAG. Compare baseline and hardened behavior on identical synthetic inputs and reproduce the report. |
| v0.2.0 — Reporting and deployment | Publish tested reporting, benchmark definitions, screenshots from a verified run, and deployment steps. |
| v0.3.0 — Advanced AI Safety | Demonstrate scoped tools, input handling and exposure checks with regression evidence and documented residual risk. |
| v0.4.0 — Advanced AI Evaluation | Add retrieval and response metrics, regression thresholds, failure analysis and recorded provider configuration for evaluation runs. |
| v1.0.0 — Stable advanced platform | Verify compatibility, upgrades, recovery and deployment from a clean checkout. Review security and reliability limits. |

For each release, test a fresh installation, run the complete suite and verify the dashboard against a disposable database. Update the changelog, document migration or rollback steps and tag only after all gates pass.
