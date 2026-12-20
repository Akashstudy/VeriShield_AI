# Deploy the public portfolio demo

The [live portfolio demo](https://verishield-ai-portfolio.streamlit.app/) runs on Streamlit Community Cloud using its Linux Python 3.14 runtime (observed version 3.14.11). It serves `public_demo.py` from `Akashstudy/VeriShield_AI` on `main`. Community Cloud uses `requirements.txt` to install this project and its pinned direct dependencies from `pyproject.toml`. The app also reads the committed `.streamlit/config.toml`. [Dependency setup](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies) · [Repository layout](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/file-organization)

## Preview locally

From the repository root in PowerShell, run

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run public_demo.py --server.address 127.0.0.1
```

Open the local URL printed by Streamlit. On this development branch check **Try Demo**, a custom prompt, both quality suites and the safety comparison under **New Test**. Open **Results & Reports** for downloads and **Help & Integration** for reference material. The currently published interface predates these navigation changes.

## Recreate the deployment

1. In Community Cloud select **Create app** and choose `Akashstudy/VeriShield_AI`, branch `main`, and `public_demo.py` as the entry point.
2. Select the available subdomain. The original deployment uses `verishield-ai-portfolio`.
3. In **Advanced settings** select Python **3.14** and leave **Secrets** empty. Choose **Deploy**. [Community Cloud deployment steps](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
4. Open the deployed URL and repeat the preview checks. Verify the mock label, the hardened employee escalation denial, the benchmark library, the threat model and the report downloads.

## Configuration and storage

| Setting | Portfolio app | Local workbench |
| --- | --- | --- |
| `VERISHIELD_DB` | Unused | Optional SQLite path. Defaults to `var/verishield.sqlite3`. Back up the file before an upgrade. |
| `VERISHIELD_MODEL`, `OPENAI_API_KEY` | Unused. Leave secrets empty. | Optional local live CLI and workbench. Set credentials through a secret manager. |
| `VERISHIELD_GEMINI_MODEL`, `GEMINI_API_KEY` | Unused. Leave secrets empty. | Optional local Gemini provider. See the [Gemini setup](EVALUATION.md#run-locally-with-gemini). |
| `VERISHIELD_ENABLE_LOCAL_HOSTED` | Unused | Set to `1` only for a local or access-controlled workbench. Each live test requires explicit consent. |
| `VERISHIELD_APP_ENDPOINT` | Unused. Leave unset. | Optional [local application](LOCAL_APPLICATION.md) on the same computer. Bind the dashboard to `127.0.0.1`. |
| Streamlit configuration | Checked-in theme, headless launch, usage reporting disabled, CORS and XSRF protections enabled | Same settings. Use the loopback address for the interactive local workbench. |

Older local environment settings with the `VOICEGUARD_` prefix still work when the corresponding `VERISHIELD_` setting is absent. With no database override, an existing `var/voiceguard.sqlite3` is reused if `var/verishield.sqlite3` does not exist.

The public app reads bundled synthetic fixtures and keeps one benchmark snapshot and at most four predefined scenario results per process. Cache entries disappear when the process restarts. New Test also accepts a custom prompt of up to 500 characters and runs one case through the hardened assistant with the deterministic mock. The draft and latest interactive result stay in the visitor’s Streamlit session. Custom prompts and results stay out of the shared cache, database, and benchmark reports. The fixture baseline runs only inside the predefined comparison. New Test exposes only synthetic profiles and tools.

The host manages capacity and can hibernate or restart the process. Treat this as a portfolio demo. Record the branch commit before updating. For rollback, point the published app at a branch carrying the previous verified release and repeat the smoke checks.

The local suite passed 181 tests on Windows with Python 3.13. The public Linux deployment showed 28/28 EvalForge cases, 18/18 hardened safety cases, and 6/6 legitimate cases. The hosted Playground denied the employee escalation. The browser check also reached the Benchmark Library, Threat Model and Reports export controls.

During the first update, Cloud briefly served a newer entry point with an older installed package while dependencies rebuilt. The logs showed a successful rebuild and server restart, and the refreshed app loaded the new pages. After future updates, check **Manage app** for dependency completion before diagnosing a transient error.
