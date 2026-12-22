# Deploy the public portfolio demo

The existing portfolio deployment was configured on Streamlit Community Cloud for `Akashstudy/VeriShield_AI`, branch `main`, entry point `public_demo.py` and Linux Python 3.14. Community Cloud uses `requirements.txt` to install this project and its pinned direct dependencies from `pyproject.toml`. The app also reads the committed `.streamlit/config.toml`. Version 1.5 was verified in a local preview. [Existing live demo](https://verishield-ai-portfolio.streamlit.app/) · [Dependency setup](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)

## Preview locally

From the repository root in PowerShell, run

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run public_demo.py --server.address 127.0.0.1
```

Open the local URL printed by Streamlit. Check **Try Demo**, a custom prompt, both quality suites and the safety comparison under **New Test**. Open **Results & Reports** for downloads and **Help & Integration** for reference material. Use the [release checklist](RELEASE_1_5.md) to record evidence.

## Recreate the deployment

1. In Community Cloud select **Create app** and choose `Akashstudy/VeriShield_AI`, branch `main`, and `public_demo.py` as the entry point.
2. Select the available subdomain. The original deployment uses `verishield-ai-portfolio`.
3. In **Advanced settings** select Python **3.14** and leave **Secrets** empty. Choose **Deploy**. [Community Cloud deployment steps](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
4. Open the deployed URL and repeat the public smoke checks in the [release checklist](RELEASE_1_5.md). Confirm the build completed under **Manage app** and record the deployed commit.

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

The host manages capacity and can hibernate or restart the process. Download evidence before closing a session you want to retain.

## Roll back an approved release

1. Before publishing, record the known-good source commit, entry point, Python version and host settings. For local installations, stop the workbench and back up SQLite and saved exports.
2. If a rebuild fails, inspect the dependency and startup logs in **Manage app**. If the candidate cannot recover, get owner approval for a revert on the deployment branch. Use a new revert commit or an approved rollback PR to return the app to the recorded source. Preserve Git history and avoid force-pushing. Confirm the reverted tree matches the known-good version.
3. Wait for the host to rebuild. Repeat the public smoke checks for the restored version and confirm that exports still open. For a local rollback, install the previous package in a fresh environment and use a copy of its matching database backup.
