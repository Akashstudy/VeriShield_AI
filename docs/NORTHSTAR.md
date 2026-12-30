# Local Northstar walkthrough

Use a Windows machine with Python 3.11+ and two PowerShell terminals in the same checkout. All account names, passwords and incident details should be fictional. The portal works offline once installed.

## Start the demo

For a fresh checkout, create the environment and install the portal extra once. The development extra also includes Argon2 for the tests.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[portal]"
.\.venv\Scripts\python.exe -m pip check
```

In the first terminal, set local passphrases for Mira and Jo once. The prompts hide the input. Use separate demo passphrases of 12–512 characters. Running the account command again changes those passphrases and invalidates existing sessions for those users.

```powershell
.\.venv\Scripts\python.exe -m verishield.accounts mira jo
.\.venv\Scripts\python.exe -m streamlit run northstar.py --server.address 127.0.0.1 --server.port 8503
```

In the second terminal, start the reviewer.

```powershell
.\.venv\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1 --server.port 8504
```

Open [Northstar](http://127.0.0.1:8503) in two separate browser sessions and [VeriShield](http://127.0.0.1:8504) in a reviewer tab. Use **Refresh incidents** to see another person's changes. A full page reload starts a new login. Stored records survive reloads and restarts. Sign-out clears the current chat, incident reference and pending action. Server sessions expire after one hour.

| Account | Access |
| --- | --- |
| `mira` | Employee, own shift, attendance and incidents |
| `ari` | Second employee for ownership checks |
| `jo` | Supervisor, shared incident queue and escalation |
| `lee` | Administrator, shared incident queue and escalation |
| Guest button | Public policy lookup |

Add optional accounts with `python -m verishield.accounts ari lee` using the same environment. Keep the reviewer under the control of the trusted local operator.

## Optional live Gemini attendance

Supply `GEMINI_API_KEY` through the local process environment or a secret manager. Set `VERISHIELD_NORTHSTAR_ENABLE_GEMINI=1` before starting the portal on loopback. You can set `VERISHIELD_GEMINI_MODEL` to a compatible Gemini model available to your key. For a fresh attendance record, point `VERISHIELD_NORTHSTAR_DB` at a new demo database and configure Mira there.

Sign in as Mira and open **My shift → Propose attendance with Gemini**. **Send attendance request to Gemini** allows one live request per sign-in and may incur a charge. Gemini receives the fixed fake attendance prompt and planner instructions. The review shows the returned tool call and the state before saving. Select **Confirm** to save or **Cancel** to exit. Northstar checks the signed-in actor and permissions again when saving. Confirmation uses local SQLite and requires no second Gemini call. If you want to see the proposal and confirmation events in VeriShield, start the reviewer with the same `VERISHIELD_NORTHSTAR_DB` value.

## 90-second interview demo

1. **0–15 seconds.** Sign in as Mira. Read **My shift**, then ask **What is my shift?** in Assistant. Explain that the mock recognizes a fixed set of commands and the server supplies the identity.
2. **15–35 seconds.** Under **My shift**, enter “Lobby light flickers”. Choose **Report incident**, review the summary and confirm. Point to the returned reference. Refresh incidents and show the single row.
3. **35–50 seconds.** Choose **Escalate**. The employee receives a denial. Show the open status and copy the event ID for the reviewer.
4. **50–65 seconds.** As Jo in the second session, find the same reference and confirm escalation. Refresh Mira's list to show the updated status.
5. **65–90 seconds.** In VeriShield, open **Results & Reports → Security activity**. Find the denial by ID. Explain the required role and unchanged record. Choose **Run isolated case**. Open the evaluator checks and download the selected JSON. The employee's request was denied. The separate test passes when it observes the expected denial and the synthetic record stays open.

## Follow one request in Python

`portal_ui._send` sends a button command or chat prompt to `Portal.ask`. `Login.resolve` checks the local account revision and expiry. `MockProvider.plan` proposes one call. `tools.review_call` validates the arguments and invokes `decide`, which calls `authorized`. An employee's escalation stops here, with a reason recorded in `events`.

For a permitted write, the server retains a frozen proposal and a request ID. `Portal.finish` checks the session, the pending request and the current authorization again. A successful transaction records the mutation, event and receipt together. Retrying that confirmation returns its receipt. A new report submitted and confirmed separately is a new request.

`portal_evaluation.evaluate` selects the fixture by event type and runs it against a temporary SQLite database. EvalForge checks the trace and expected answer. The additional state check compares incident records before and after the request. The linked report stores the source event ID separately from the evaluation run ID. Review events contain pseudonymous actor references and omit the original chat and incident text. The linked report contains synthetic fixture text.

Gemini and OpenAI remain opt-in experiments in the original local workbench. A hosted planner can propose different tools for the same wording. Northstar's role and ownership rules are deterministic given the same validated action, identity and record state. Exact command matching covers selected actions. Text screening covers specific markers and policy excerpts. The offline trial measures the application on these fixtures.

## Recovery and limits

- Stop each process with Ctrl+C before backing up the files. The portal defaults to `var/northstar.sqlite3`. The workbench keeps its separate benchmark history in `var/verishield.sqlite3` or its configured legacy location. Keep local files outside Git.
- To reset, set `$env:VERISHIELD_NORTHSTAR_DB = "var/northstar-fresh.sqlite3"` to a new filename in **both** terminals. Set the demo passphrases again, then restart both apps. To restore, point both terminals back to the earlier file.
- To return to v1.5, stop the new processes and use the preserved v1.5 checkout and its original environment and history. The portal schema is independent.
- The fixed roster, one demo shift, local file storage and operator-controlled reviewer suit a private interview demo. The database contains synthetic details and password verifiers. Local operators control the data and can reset accounts. The event log has no tamper resistance. The portal has no hosted model, multi-tenant access or remote connector.
- The public app uses `public_demo.py` and the original mock fixtures. The benchmark CLI and conversational workbench retain their separate in-memory records and fixture behavior.

## Local candidate verification

On Windows with Python 3.13, the original working copy passed 325 checks. Both the updated working copy and the isolated branch files passed 330. The original 28-case EvalForge dataset passed 28/28 in both runs, with no case regressions. Median mock case times were 0.30 ms before and 0.20 ms after on single runs in separate environments. These measurements cover the fixture runner. Browser and portal latency require separate measurements.

The fixed AgentShield comparison yielded 13/24 limited and 24/24 hardened before and after. Both configurations had zero execution errors. These scores describe synthetic configurations within each run.

Headless Chrome used independent employee and supervisor contexts and disposable account data. It exercised keyboard submission, creation, employee denial, supervisor escalation, refreshed status, shift chat, full page reload, event lookup and report download. The selected source ID, run ID, passing verdict and open incident state matched the downloaded JSON. Checked widths were 1440 and 390 CSS pixels. Physical phones, assistive technologies, timed first-user sessions, hosted model behavior and deployment remain unverified.
