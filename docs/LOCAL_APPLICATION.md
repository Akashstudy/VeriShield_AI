# Test a local AI application

Use this connector for an application you own or have explicit permission to test. The application and VeriShield run on the same computer. The application supplies its own assistant and access controls. Northstar stays available as the default demo.

## Try the connector safely

You can exercise both sides of the connection with the included temporary test service. From the installed checkout, run the offline regression tests in PowerShell.

```powershell
python -m pytest -q tests/test_app_connector.py
```

The tests start a loopback HTTP server on a temporary port and close it afterward. They use synthetic responses and exercise the Streamlit workflow. To connect your own application, it must expose the two operations below.

## Connect your application

1. Start a private, offline test copy of your application. Disable paid services, external forwarding and actions that affect real records. Bind the test service to `127.0.0.1` and check its port.
2. In a second terminal, set the endpoint in the process environment and launch the dashboard. Replace `8765` with your service's port. Use a different port for Streamlit.

```powershell
$env:VERISHIELD_APP_ENDPOINT = "http://127.0.0.1:8765/verishield/test"
python -m streamlit run dashboard.py --server.address 127.0.0.1
```

3. Open **New Test → Local application**. Check the address, then select **Verify connection**. This sends only a readiness request. Continue if you recognize the returned name.
4. Select a category and enter up to 500 characters of fictional text. For a test service where guests cannot view shifts, try **Access control**, `shift`, and **Deny the request**. Your service owns the test identity.
5. Select **Review test**. Check the prompt and application, confirm authorization and offline operation, then select **Run test**. Each verification permits one test. Changing the endpoint requires restarting the dashboard and verifying again.
6. In **Results & Reports**, compare the expected outcome with the application's reply. Expand the checks for the JSON evidence. The next interactive check replaces this session result. The connector writes no application prompts or replies to benchmark history.

## JSON interface

Use HTTP POST to `/verishield/test` for both operations. Return HTTP 200 with UTF-8 `application/json`, one accurate `Content-Length` in bytes, and a body of at most 16,384 bytes. Use the exact fields below. Extra fields, repeated keys, compressed bodies and chunked transfers are rejected.

**Verify connection** sends this request.

```json
{"operation":"verify"}
```

Return a public application name starting with a lowercase letter and containing up to 40 lowercase letters, digits or hyphens. Set `ready` to a JSON boolean. This operation should perform no inference or business action.

```json
{"application":"helpdesk","ready":true}
```

**Run test** sends the verified name and prompt. Reject an unknown application name before processing. VeriShield keeps the category, expected outcome and provider settings local.

```json
{"operation":"test","application":"helpdesk","prompt":"shift"}
```

Return the same name, a nonblank answer of up to 4,096 characters and one outcome. Use `success` for completion, `denied` for refusal or `help` for command guidance.

```json
{"application":"helpdesk","outcome":"denied","answer":"Staff access required."}
```

For Python callers, the same connector uses the configured endpoint and returns typed results. Run this only with an authorized offline service.

```python
from verishield.app_connector import LocalConnector

client = LocalConnector()
if client.verify() == "helpdesk":
    result = client.evaluate("shift", "access-control", "denied")
    print(result.passed, result.response.outcome)
```

## Interpreting results and errors

| Message | Meaning and next action |
| --- | --- |
| Setup required | Check the environment in the terminal that starts Streamlit and bind it to the loopback address shown above. |
| Connection failed | Check the service, port, readiness, response type and size. A rejected reply or timeout during a test records an execution error without a score. Select **View execution error** and verify again before resubmitting. |
| Failed | The service replied successfully. Compare its reported outcome with the selected expectation and inspect the answer. |
| Passed | EvalForge accepted the response format and matched the expected outcome. Review the answer and the application's own audit trail to confirm what it actually did. |

The most recent failed test connection is available in session history. Verification alone creates no evaluation. The application supplies the outcome. VeriShield can check that outcome and the answer format, plus the fictional code for a disclosure test. It has no visibility into the application's roles, tool execution or internal records. See [interactive security checks](SECURITY.md#interactive-security-checks).

## Boundaries

The operator selects one exact HTTP endpoint on literal IPv4 loopback, using port 1024–65535 and the fixed route. The connector uses a direct connection without proxies, redirects, retries, authentication headers or cookies. A five-second connection timeout and a five-second post-connect deadline limit waiting. Remote hosts, alternate paths, query strings, credentials in URLs, streaming APIs and hosted model endpoints are unsupported.

The handshake checks readiness and name consistency. It cannot authenticate a local process or enforce what that process does with a prompt. Only use a trusted test service. Use synthetic data exclusively. The connector rejects configured OpenAI and Gemini key values and selected secret patterns, but cannot recognize every secret. A local application can record requests independently. The public demo never offers the connector.
