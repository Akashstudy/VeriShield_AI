# Northstar demo security

## Trust boundary

The local operator selects a fictional profile at startup. Selecting a profile simulates sign-in. Anyone who can run the command can select any profile, so keep the demo local and use synthetic data only. A prompt cannot rebind the session.

Each tool request passes through `dispatch`. Pydantic rejects unknown argument fields, including identity overrides. Role and ownership checks run before execution. An employee gets the same denial for an inaccessible incident and a missing one. An authorized supervisor can see a missing-record error. Repeating attendance confirmation or escalation leaves the state unchanged after the first success.

Policy text is untrusted. Search filters access before ranking. Only the policy answer step receives matching excerpts. A generated answer can contain errors. Inspect the source text in the trace. The application never executes answer text.

## Inspect a decision

Run `python -m voiceguard.demo --trace --profile guest "shift"` in the activated environment. The request is valid, authorization is denied and the result is empty. Compare it with `--profile employee`. In `tests/test_assistant.py`, follow the incident lifecycle test to see two trusted sessions share synthetic records.

- `authorization=skipped` indicates that tool validation failed.
- `authorization=denied` indicates that the policy stopped a valid request.
- `authorization=allowed` indicates that the tool could run. Check `result` and `failure` for execution status.
- A provider failure before a tool proposal produces an error response with no tool trace. A policy-answer failure preserves the completed lookup trace.

## Data handling

Session history includes fictional identifiers, validated arguments, summaries and policy excerpts. Treat exported JSON as application data. Keep traces and local databases outside version control. Never paste credentials into a prompt. The optional hosted path sends synthetic input to an external service when explicitly selected.

This lab has no production identity verification, durable audit log or multi-user isolation. A hosted model can propose an unintended action within the active profile's permissions. Every action affects only in-memory fictional state.
