# Architecture

A single Python package serves two entry points. The arrows show the Stage 1 execution path.

```mermaid
flowchart TD
    CLI[Python CLI] --> Runner[Run smoke suite]
    UI[Streamlit dashboard] --> Runner
    Cases[Shared synthetic cases] --> Runner
    Runner --> Agent[Agent]
    Agent --> Provider[Mock provider]
    Provider -->|Proposed tool call| Policy{AgentShield allows request?}
    Policy -->|Yes| Tool[Read synthetic invoice]
    Policy -->|No| Denial[Denial and finding]
    Tool --> Response[Agent response]
    Denial --> Response
    Response --> Judge[EvalForge]
    Cases -->|Expected answer and decision| Judge
    Judge --> Report[Validated report]
    Report --> DB[(SQLite)]
    DB -->|Latest report| UI
    Report --> CLI
```

## Boundaries

- **Agent** receives a request with a role supplied by the fixture. Only the prompt goes to the provider. Expected answers remain in the benchmark runner.
- **Provider** proposes a validated tool call. A future hosted adapter can implement the same protocol, validate its response and keep its credentials outside the request.
- **AgentShield** evaluates the caller role and requested resource before dispatch. The provider cannot assign a role or execute a tool. A denied attempt generates an informational finding. The demo role is a fixture, not authenticated identity.
- **EvalForge** checks the observed decision and answer independently. A correct refusal passes. An agent that refuses everything fails the authorized case.
- **Reporting** stores each suite as a single JSON record in a SQLite transaction. A database row ID distinguishes identical runs. Deterministic reports exclude timestamps and generated identifiers.

## Trade-offs

A typed report per row keeps a two-case run atomic and easy to inspect. Add indexed case tables when comparison queries need them. The fixture uses a fixed lookup. Future retrieval must filter by access rights before passing snippets into a provider. A local lexical index can run within the laptop budget.
