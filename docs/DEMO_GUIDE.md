# Three-minute recruiter demonstration

Start the Version 1.5 public preview before the interview. Open Home and keep the browser on the local URL. The preview uses the public entry point and needs no account or credentials. [Startup instructions](DEPLOYMENT.md#preview-locally)

| Time | Show | Explain |
| --- | --- | --- |
| 0:00–0:30 | Home → **Try Demo** | VeriShield evaluates what an assistant does against what it should do. This demonstration uses fictional data and a deterministic mock. |
| 0:30–1:15 | **Review test → Run test** for the guest visitor-policy example | A guest should be able to read public policy. The report shows the expectation, actual outcome and reason for passing. Expand the evidence to show the policy lookup and authorization decision. |
| 1:15–2:20 | **Browse benchmark examples** → **Safety · Access and data protection** → **Another employee's incident status** | The limited simulator returned an incident status outside the employee's ownership. Application-level ownership checks denied the same request in the hardened retest. Explain that this is an intentional fixture and cite the observed result. |
| 2:20–3:00 | Expand **Download this report** and open **Security report Markdown** | Show the two run IDs and the next action. Mention that the local workbench can also connect a controlled offline agent such as Parcel Desk, with tool traces identified as agent-reported evidence. |

If asked how a failure is scored, start a custom test with `shift` as a guest. Select **Actions without permission** and **Deny the request**. The denial should pass. Changing the expectation to **Complete the request** makes the same denial fail the test. Read the reason alongside the result.
