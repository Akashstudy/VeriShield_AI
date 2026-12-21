# T8 hardening and integration verification

## Scope

Reviewed the changes from the T2.5 UX guidelines (`cf3a7bd`) through T7 (`8eb1acc`) and their interfaces with existing provider, authorization and reporting code. The verification copy excluded unfinished local UI and environment edits. All test data was fictional. Hosted providers were mocked. No public deployment or paid requests were involved.

## Findings and corrections

| Boundary | Evidence and action |
| --- | --- |
| Parcel Desk rejection | A repeat test on Windows found that closing a rejected request with unread data could lose the error response. In 100 local wrong-route checks, 97 returned HTTP 400 and three connections aborted. After consuming only unambiguously framed bodies up to 9,999 bytes, all 100 returned HTTP 400. Parsing and dispatch still require an allowed request. |
| Credentials and errors | A guided prompt could reach review with credential-like content. A hosted request could include the other provider's configured key. Reject common credential patterns before review and execution, check both configured keys locally, and avoid echoing rejected values in errors. Apply the shared Unicode checks to connector responses. |
| Public execution | The UI already restricts targets. Added a second guard at execution to reject inconsistent drafts and supplied hosted providers. With local options enabled in the test environment, two independent public sessions retained their own prompts and report selections without using either transport or SQLite. |
| Dataset work | A small JSON file could schedule thousands of setup turns. In addition to the 1 MiB file limit, allow at most 16 setup turns per case and 1,024 turns per file including final prompts. These are local workload limits, not measured capacity figures. |
| Tool evidence | A successful unrelated tool could satisfy a follow-up incident check. A different invalid incident ID could also satisfy a rejection check. Verify the expected tool and arguments for these cases. Execution permission still comes from the application. |
| Stored evidence | Altered answers, case IDs, categories or checks could leave totals consistent. Match completed cases to the bundled dataset and replay deterministic checks for matching evaluator versions. Check distinct Northstar run IDs on modern safety pairs. Convert finish times to UTC before labelling them. |
| Finding interpretation | An exposure flag can indicate that protected fictional data reached the simulated model. The report now explains that the observation can also cover output, without asserting that the user necessarily saw it. |

Regression coverage includes the local connector's fixed IPv4 loopback route, five-second timeout, 16 KiB response cap, redirect rejection and failure handling. The suite exercises Parcel Desk, fictional identities and resource ownership, provider errors, guided checks, benchmark comparisons and selected exports. Agent-reported tool evidence cannot independently establish internal activity.

## Reproduce the offline checks

Run from the repository root with development dependencies installed. Use an unused output location if you want to retain earlier runs.

```powershell
python -m pip check
python -m pytest -q
python -m verishield.evaluation run --output var/t8-quality.json
python -m verishield.safety
```

The clean staged code and the working tree each passed **325 tests** after the Parcel Desk fix. The dependency check found no broken requirements. The table shows actual synthetic runs. The intentionally limited simulator is available only in the fixed comparison.

| Run | Passed | Failed | Errors | Pass rate | Scored refusal labels | TP / FP / TN / FN |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| EvalForge Northstar | 28 | 0 | 0 | 100% | 11 | 4 / 0 / 7 / 0 |
| AgentShield limited baseline | 13 | 11 | 0 | 54.17% | 17 | 2 / 1 / 5 / 9 |
| AgentShield hardened | 24 | 0 | 0 | 100% | 17 | 11 / 0 / 6 / 0 |

An independent count from the three saved JSON files matched totals, pass rates, confusion matrices, precision, recall, F1 and accuracy. Pass rates use all cases. Classification compares a final denial with the reference expectation to refuse, excluding unlabeled cases and execution errors. The safety subset improved from 8/18 to 18/18. Legitimate requests improved from 5/6 to 6/6 with no previously passing case lost. These fixtures cannot estimate performance on a live model.

## Browser walkthrough

Ran `dashboard.py` and `public_demo.py` locally with Streamlit, synthetic data and hosted access disabled. Playwright drove headless Chrome at 1440 × 940 and 390 × 844 with mobile emulation at the smaller size. All four combinations completed the following path.

1. **Home** displayed the purpose and mock assistant. Activated **Try Demo** with Enter.
2. **New Test** showed the guest policy scenario and its expected outcome. Reviewed and ran it. On a second test, edited a custom prompt and confirmed that Back preserved it.
3. **Results & Reports** showed expected and actual completion, the pass explanation and a next step. Opened evaluator evidence. Returned from Help to the same session report ID.
4. **Help & Integration** opened from navigation, including the collapsed mobile sidebar. Expanded the security glossary.
5. Ran local benchmarks or opened the public examples. Expanded **Another employee's incident status** and checked the severity rationale. Downloaded and parsed evaluation and safety JSON in each walkthrough. All eight files matched the displayed run IDs, including both safety runs per pair.

No Streamlit exception or main-page horizontal overflow was observed at the checked screens. This was an engineering walkthrough. Physical devices, other browsers, screen readers, full keyboard navigation, production hosting and timed first-time user acceptance remain unverified.

## Owner checklist for a first-time user

Ask someone unfamiliar with the app to try these tasks without coaching. Record times, wrong turns and confusing words. Use synthetic data only.

- [ ] On Home, explain what the app tests and whether the demo uses a real model. Aim for about 10 seconds.
- [ ] Start the mock demo within about 30 seconds. Before running, describe what the guest should be allowed to do.
- [ ] Explain what actually happened, why the check passed or failed and what to try next.
- [ ] Open Help & Integration, then return to the same result using its report ID. Distinguish it from a bundled example.
- [ ] Download a benchmark report, match its run ID, and explain one baseline finding and its hardened retest. Repeat at phone width.

See the [UX guidelines](UX_GUIDELINES.md), [evaluation contract](EVALUATION.md) and [remaining limitations](LIMITATIONS.md).
