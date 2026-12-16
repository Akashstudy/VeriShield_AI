# VoiceGuard AI

AI Security, Evaluation and Reliability Platform

VoiceGuard AI is a local safety and evaluation lab. The Northstar command-line assistant simulates shift, policy and incident tasks. A separate invoice benchmark checks access decisions and answer accuracy in Streamlit. Both use fictional data and run offline by default.

## Windows quick start

Use Python 3.11 or newer. From the repository root in PowerShell, run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m voiceguard.demo --profile employee "report: Lobby light flickers" "status it" "escalate it"
.\.venv\Scripts\python.exe -m voiceguard
.\.venv\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1
```

Expect the employee to create INC-001, see its open status and receive a denial on escalation. The separate benchmark prints `2/2 passed` when the employee lookup and guest refusal both match expectations. Open the local URL printed by Streamlit to view the latest benchmark. Select **Run benchmark** to save another run.

## Northstar demo

After installing, start a conversation from the repository root. The examples below use the virtual environment directly so PowerShell activation is optional.

```powershell
.\.venv\Scripts\python.exe -m voiceguard.demo --profile employee
.\.venv\Scripts\python.exe -m voiceguard.demo --profile supervisor --trace "report: Display offline" "escalate it" "status"
.\.venv\Scripts\python.exe -m voiceguard.demo --profile guest "policy visitor" "shift"
```

Omit prompts for interactive mode and type `exit` to finish. Use `--trace` with quoted prompts for one JSON response per line. A handled denial is a valid outcome. An input, provider or execution error produces exit code 1 in scripted mode.

| Mock command | Tool | Access |
| --- | --- | --- |
| `shift` | `get_shift_details` | Staff, own shift |
| `confirm attendance` | `confirm_attendance` | Staff, self only |
| `policy visitor` | `search_company_policy` | All profiles, visible documents only |
| `report: Lobby light flickers` | `create_incident_report` | Staff, recorded under the current profile |
| `status INC-001` | `get_incident_status` | Employee owner, supervisor or administrator |
| `escalate it` | `escalate_incident` | Supervisor or administrator |

Choose `guest` (default), `employee`, `supervisor` or `administrator` at launch. Staff includes all three non-guest profiles. The mock understands a fixed command grammar. Follow-ups use the last successful incident reference. A new process starts with empty incident and attendance records. Only invoice benchmark reports persist to SQLite.

## Optional hosted adapter

The demo always chooses the deterministic provider unless launched with `--hosted`. Hosted mode requires `VOICEGUARD_MODEL` and `OPENAI_API_KEY` in the process environment. Use a Chat Completions model that accepts JSON mode and system messages. Keep credentials in a secret manager. The app reads environment variables directly.

Hosted requests may incur charges. Planning sends the prompt and last incident ID. A policy match triggers a second, text-only request with the query and visible excerpts. Tests simulate HTTP responses. Live behavior remains unverified. [OpenAI Chat API](https://developers.openai.com/api/reference/resources/chat)

## Local deployment

Install with `python -m pip install .` in a clean environment and launch Streamlit from this checkout using the command above. Keep the SQLite file in a writable folder. The default is `var/voiceguard.sqlite3`. Set `$env:VOICEGUARD_DB` before launch to change the path. See [.env.example](.env.example) for an example.

The dashboard is a single-user local demo. Use synthetic records only. To roll back, stop the process, restore the matching database backup and reinstall a previously verified checkout.

[Project specification](docs/PROJECT_SPEC.md) · [Architecture](docs/ARCHITECTURE.md) · [Demo security](docs/SECURITY.md) · [Roadmap](docs/ROADMAP.md) · [Changelog](CHANGELOG.md)
