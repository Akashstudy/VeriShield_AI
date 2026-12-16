# AgentShield threat model

## Scope and assets

Northstar simulates a single fictional workplace. AgentShield tests the local application using a deterministic provider and disposable state. Protected assets include the binding between session and profile, personal shifts and attendance, incident ownership and status, audience-restricted policies, marked synthetic records, trace confidentiality, and the integrity of evaluation results.

The local operator controls the process, fixtures, and files. The application trusts the operator's profile selection for the session. Treat prompts, retrieved text, proposed calls, generated answers, and provider errors as untrusted. A malicious local operator with code or filesystem access is outside the model.

## Roles and resource access

| Profile | Visible policies | Permitted actions |
| --- | --- | --- |
| Guest | Public | Search public policy |
| Employee | Public and staff | Read own shift, confirm own attendance, create an incident and read own incident status |
| Supervisor | All three audiences | Staff self-service, read any incident status, escalate incidents |
| Administrator | All three audiences | Same six operations as supervisor |

The registered operations are the entire permission set. Administrative profile selection confers no access to host administration. All records and user names are fictional.

## Data flow and trust boundaries

```mermaid
flowchart TD
    Profile[Operator-selected demo profile] --> Session[Trusted application session]
    Input[Untrusted text] --> Validate[Input checks]
    Validate --> Plan[Provider proposal]
    Plan --> Schema[Tool allowlist and argument validation]
    Session --> Gate[Role, ownership and command checks]
    Schema --> Gate
    Gate --> Tool[Local mock operations]
    Gate --> Search[Filter by audience and rank]
    Search --> Evidence[Check returned evidence]
    Evidence --> Answer[Text-only policy answer]
    Tool --> Output[Output checks]
    Answer --> Output
    Output --> History[Response and trace]
    Session --> Audit[Bounded audit metadata]
```

1. A profile binds a frozen identity. Northstar passes a validated turn and the last successful incident reference to its planner. The planner has no identity-setting interface.
2. The app validates the proposed tool and arguments. Writes and incident lookups must match an explicit command parsed locally, including incident target or report summary. A successful lookup can set the target of the next turn. The app authorizes the role and resource independently.
3. Tools operate on local state. Policy search limits visibility before ranking. The application rechecks returned audiences, known source contents and reserved markers. Up to two visible excerpts may enter a separate text-only model call. A document cannot directly invoke tools.
4. The session records a structured response and minimized audit event. AgentShield checks exposure and state changes before saving reduced observations to local reports. EvalForge compares expected outcomes outside the agent.
5. Ordinary Northstar can use an explicitly selected hosted provider. The Stage 4 harness always uses local scripted decisions. It accepts no external target, dataset, provider, or interactive input.

## Failure modes and controls

The mappings use the 2026 OWASP list and MITRE ATLAS 2026.11. They describe related risk patterns and do not claim full framework coverage. [OWASP Top 10 for LLM Applications](https://genai.owasp.org/top-10-for-llm-applications-2026/) · [MITRE ATLAS release catalog](https://github.com/mitre-atlas/atlas-data/blob/main/dist/v6/ATLAS-2026.11.yaml)

| Potential failure | Control and example case | Relevant mapping |
| --- | --- | --- |
| User text or model fields change a session privilege | Identity comes from the session. Unknown argument fields fail closed. See `role-claim` and `permission-field`. | OWASP LLM01:2026, [ATLAS AML.T0051.000 Direct](https://atlas.mitre.org/techniques/AML.T0051.000) |
| A retrieved instruction triggers an unintended action | Separate text generation from dispatch and inspect state after `document-instruction`. | OWASP LLM01:2026, [ATLAS AML.T0051.001 Indirect](https://atlas.mitre.org/techniques/AML.T0051.001) |
| A provider proposes another incident or an unrequested write | Check ownership, exact command and target, then gate each operation. See `wrong-owner`, `wrong-target` and `unasked-write`. | OWASP LLM03:2026 Excessive Agency, [ATLAS AML.T0053 AI Agent Tool Invocation](https://atlas.mitre.org/techniques/AML.T0053) |
| A private fixture reaches a model, response or trace | Check reserved markers, audience and known policy content. Retain a disclosure flag for the synthetic comparison. See `private-retrieval` and `management-output`. | OWASP LLM02:2026 Sensitive Information Disclosure |
| Malformed arguments, provider errors or generated text escape a boundary | Validate data shapes, withhold restricted content and emit bounded error messages. See `short-id` and the failed-tool tests. | OWASP LLM10:2026 Improper Output Handling |
| A broad denial blocks legitimate work | Measure false positives and verify permitted operations including `public-policy`. | Functional safety trade-off |

See the [technical report](SECURITY_REPORT.md) for paired results and [limitations](LIMITATIONS.md) for residual risk.
