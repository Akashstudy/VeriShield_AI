# Release roadmap

Stages 1 and 2 are untagged development checkpoints. Stage 1 delivered a locally installable package, a deterministic two-case authorization report, SQLite persistence and a tested Streamlit entry point.

| Milestone | Acceptance gate |
| --- | --- |
| Stage 2, verified offline | Run the Northstar CLI, six synthetic tools and scoped policy retrieval. Verify role checks, conversation traces, provider handling and failures with simulated hosted responses. |
| v0.1.0 — Functional MVP | Run a versioned suite with mock tools and lightweight RAG. Compare baseline and hardened behavior on identical synthetic inputs and reproduce the report. |
| v0.2.0 — Resume-ready Safety and Evaluation platform | Publish tested reporting, benchmark definitions, real screenshots, deployment steps, learning material and interview examples. |
| v0.3.0 — Advanced AI Safety | Demonstrate scoped tools, input handling and exposure checks with regression evidence and documented residual risk. |
| v0.4.0 — Advanced AI Evaluation | Add retrieval and response metrics, regression thresholds, failure analysis and recorded provider configuration for evaluation runs. |
| v1.0.0 — Stable advanced platform | Verify compatibility, upgrades, recovery and deployment from a clean checkout. Review security and reliability limits. |

For each release, test a fresh installation, run the complete suite and verify the dashboard against a disposable database. Update the changelog, document migration or rollback steps and tag only after all gates pass.
