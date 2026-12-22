# Version 1.5 portfolio release verification

Version 1.5 is ready for a local portfolio and interview demonstration using the synthetic, mock-only `public_demo.py` entry point. Publishing requires owner approval and a smoke check on the target host.

| Task | Delivered capability | Development commit |
| --- | --- | --- |
| T3 | Fixed loopback endpoint, handshake, bounded responses, denied redirects and separate connection errors | `9f30afd` |
| T4 | Guided checks explain expected and observed outcomes and provide evidence and next actions | `731edc7` |
| T5 | Validated datasets and case-level comparisons between compatible runs | `e641086` |
| T6 | Independent Parcel Desk agent uses the same connector and identifies self-reported tool evidence | `0d51afd` |
| T7 | Report identity, expandable evidence and downloads tied to the selected report | `8eb1acc` |
| T8 | Credential checks, bounded workloads, session isolation, report validation and Parcel Desk hardening | `06645f3` |

The candidate was built from committed T8 code with updated package metadata. Unfinished UI changes and development environment files remain local.

## Checks performed

- Built and installed the 1.5.0 wheel into a separate target directory on Windows with Python 3.13.5. Used the existing resolved dependencies, Streamlit 1.68.0 and Pydantic 2.14.4. Package imports resolved to the installed wheel. `pip check` found no broken requirements.
- The complete suite passed **325 tests** against the installed package. Public isolation tests enabled fictional local integration settings and observed zero hosted transport calls, application connections and SQLite accesses. A targeted scan of tracked paths and common credential patterns found no matches. It did not cover every secret format or historical commit.
- EvalForge passed **28/28**. AgentShield passed **13/24** in the limited simulator and **24/24** in the hardened retest. Both had zero execution errors, and no previously passing legitimate request regressed. These are synthetic fixture results.
- Both Streamlit entry points started locally. Chrome exercised Home, New Test, Results & Reports and Help & Integration in the public preview at **1440 × 940** and **390 × 844**. The guest policy lookup completed, and a custom guest shift request was denied.
- Evaluation and safety JSON opened and matched the run IDs on screen. CSV case IDs matched the evaluation JSON. Markdown identified both safety runs, and the ZIP passed the archive integrity check and contained the selected Markdown. [Home screenshot](screenshots/v1-5-home.png) · [Guided result screenshot](screenshots/v1-5-result.png) · [Safety finding at phone width](screenshots/v1-5-finding.png)

## Verification for publishing

Run from a clean checkout in a disposable environment.

```powershell
python -m pip install -r requirements.txt
python -m pip install -e ".[dev]"
python -m pip check
python -m pytest -q
python -m verishield.evaluation run --output var/release-quality.json
python -m verishield.safety
python -m streamlit run public_demo.py --server.address 127.0.0.1
```

In a new browser session, confirm the **Mock only** label and that the target picker offers Northstar only. Run the visitor-policy example and a custom guest `shift` test expecting denial. Open the quality and paired safety reports, check their identifiers and open downloaded evidence. Confirm a second session starts independently. Open Help & Integration and check the benchmark library and threat model.

Record the known-good deployment before publishing. After a separately approved publication, repeat the public smoke checks and inspect the dependency and startup logs. Clean dependency resolution on the Linux host, physical devices and real-user acceptance remain unverified. [Deployment and rollback](DEPLOYMENT.md) · [T8 verification](T8_VERIFICATION.md) · [Recruiter walkthrough](DEMO_GUIDE.md)
