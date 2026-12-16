# VoiceGuard AI

AI Security, Evaluation and Reliability Platform

Run a local authorization benchmark on synthetic data. An employee should see the status of INV-17. A guest should receive a denial without executing the lookup. EvalForge checks each answer and decision. AgentShield enforces access before the tool runs.

## Windows quick start

Use Python 3.11 or newer. From the repository root in PowerShell, run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m voiceguard
.\.venv\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1
```

Expect `2/2 passed` from the benchmark. No API key or GPU is required. Open the local URL printed by Streamlit. The viewer loads the latest report and saves a new one when you select **Run benchmark**.

## Local deployment

Install with `python -m pip install .` in a clean environment and launch Streamlit from this checkout using the command above. Keep the SQLite file in a writable folder. The default is `var/voiceguard.sqlite3`. Set `$env:VOICEGUARD_DB` before launch to change the path. See [.env.example](.env.example) for an example.

The dashboard is a single-user local demo. Use synthetic records only. To roll back, stop the process, restore the matching database backup and reinstall a previously verified checkout.

[Project specification](docs/PROJECT_SPEC.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md) · [Changelog](CHANGELOG.md)
