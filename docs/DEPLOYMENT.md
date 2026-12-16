# Deploy the public portfolio demo

Use one Streamlit Community Cloud app on Python 3.13. Deploy `public_demo.py` from the repository root. Community Cloud uses `requirements.txt` to install this project and its pinned direct dependencies from `pyproject.toml`. The app also reads the committed `.streamlit/config.toml`. [Dependency setup](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies) · [Repository layout](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/file-organization)

## Preview locally

From the repository root in PowerShell, run

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run public_demo.py --server.address 127.0.0.1
```

Open the local URL printed by Streamlit. Check Overview, the canned Playground scenarios, the full and tool-use evaluation datasets, the Safety Lab comparison, and the Reports downloads.

## Publish after approval

1. Review the release candidate and confirm the MIT license choice. Push the verified candidate to a GitHub branch when authorized.
2. In Community Cloud select **Create app** and choose the GitHub repository `Akashstudy/voiceguard-ai`, the branch containing the verified commit, and `public_demo.py` as the entry point.
3. In **Advanced settings** select Python **3.13** and leave **Secrets** empty. Review the host terms and choose **Deploy**. [Community Cloud deployment steps](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
4. Open the deployed URL in a fresh browser session and repeat the preview checks. In Safety Lab verify the results say deterministic mock. Try the employee escalation scenario and confirm the authorization decision is denied. Download a report before sharing the URL.

## Configuration and storage

| Setting | Portfolio app | Local workbench |
| --- | --- | --- |
| `VOICEGUARD_DB` | Unused | Optional SQLite path. Defaults to `var/voiceguard.sqlite3`. Back up the file before an upgrade. |
| `VOICEGUARD_MODEL`, `OPENAI_API_KEY` | Unused. Leave secrets empty. | Optional local CLI `--hosted` only. Set credentials through a secret manager. |
| Streamlit configuration | Checked-in theme, headless launch, usage reporting disabled, CORS and XSRF protections enabled | Same settings. Use the loopback address for the interactive local workbench. |

The public app reads bundled synthetic fixtures and keeps one benchmark snapshot and at most four scenario results per process. Cache entries disappear when the process is replaced or restarted. There is no database, visitor history, shared writable state, or durable report storage in the demo. Download reports to retain them. The fixture baseline runs only inside the predefined comparison. The Playground executes fixed hardened scenarios and has no upload, arbitrary prompt, URL input, or hosted provider setting.

The host manages capacity and can hibernate or restart the process. Treat this as a portfolio demo. Record the branch commit before updating. For rollback, point the published app at a branch carrying the previous verified release and repeat the smoke checks.

The candidate was verified on Windows with Python 3.13 using a clean package install, Streamlit integration tests and browser captures from the loopback app. Complete the hosted smoke check after the first deployment.
