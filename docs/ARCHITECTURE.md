# Architecture

One Python package provides the Northstar operations assistant, EvalForge and AgentShield runners, an invoice smoke CLI, and an integrated Streamlit workbench.

## Portfolio deployment

```mermaid
flowchart LR
    Visitor[Browser] --> Public[Streamlit public_demo.py]
    Public --> Scenario[Fixed hardened scenarios]
    Public --> Bench[Bundled EvalForge and AgentShield suites]
    Scenario --> Cache[Bounded process-local cache]
    Bench --> Cache
    Cache --> View[Dashboard views and downloadable reports]
    Local[Local dashboard.py] --> SQLite[(Local SQLite history)]
```

The public entry point shares presentation code with the local workbench. It caches validated bundled benchmark results in memory. Both entry points can send a custom prompt to EvalForge as a one-case dataset. Each submission creates a fresh Northstar mock session, and the latest result stays in the visitor's session. The local dashboard persists bundled benchmark runs separately. [Deployment guide](DEPLOYMENT.md)

## Stage 5 dashboard

`dashboard.py` launches the presentation module. Evaluations and Safety Lab call the existing mock and fixed-suite runners. Each safety pair is saved in a single SQLite row. The Overview and Reports pages read persisted dashboard runs. The playground uses a separate hardened assistant per selected profile and session. Its state resets when the profile changes or the operator selects Reset session.

## Stage 4 AgentShield

The `voiceguard.safety` entry point runs a closed suite through EvalForge. Each profile and prompt pair gets private demo state. The baseline simulator uses a coarse staff gate and local mock operations. Hardened trials use `Assistant.ask`, the normal application's dispatch path and an instrumented mock provider. Each observation includes state and disclosure indicators. The assessment compares compatible reports and derives demonstration findings from failed cases with observed effects. [Threat model and data flow](THREAT_MODEL.md)

## Stage 3 EvalForge

```mermaid
flowchart LR
    Dataset[Versioned JSON dataset] --> Runner[Independent evaluation runner]
    Runner --> Session[Session factory]
    Session --> Adapter[Northstar CLI adapter]
    Adapter --> Agent[Fresh assistant per case]
    Agent --> Responses[JSON response and tool trace]
    Responses --> Scores[Deterministic checks]
    Scores --> Report[Case results and aggregate metrics]
    Report --> JSON[Versioned JSON report]
    JSON --> Compare[Compatible run comparison]
```

The runner consumes fixture profiles and prompts through a session factory. It passes no expected answers, checks, or reference labels to the agent. The adapter returns JSON-shaped observations. Dataset interpretation, scoring, aggregation, and comparison run independently of the app and authorization implementation. The invoice smoke CLI keeps its original SQLite format. [EvalForge guide](EVALUATION.md)

## Stage 2 operations assistant

```mermaid
flowchart TD
    Profile[CLI profile] --> Session[Assistant session]
    Session -->|Prompt and last incident ID| Planner[Mock or hosted planner]
    Planner -->|Proposed call| Schema[Pydantic validation]
    Schema -->|Valid| Gate{Role and ownership}
    Session -->|Trusted identity| Gate
    Gate -->|Permitted operation| State[In-memory shift and incident state]
    Gate -->|Policy search| Search[Filter audience then rank excerpts]
    Search -->|Untrusted evidence| Answer[Text-only policy answer]
    Search -->|No match| Response[Structured response and trace]
    Schema -->|Invalid| Response
    Gate -->|Denied| Response
    State --> Response
    Answer --> Response
    Response --> History[Session history and optional CLI JSON]
```

`Assistant` binds a fixture profile and a fresh `DemoState` by default. Trusted callers can share a state object for multi-role tests. Each session retains its own incident reference. Only successful incident actions update it. The planner receives neither role nor permission fields.

`LLMProvider` separates planning from policy answers. Both providers return Pydantic records. The hosted adapter uses Python's HTTPS client and a configurable model and timeout. Its default timeout is 15 seconds. A failed response ends the turn with a sanitized error.

The policy search scores distinct shared terms, breaks ties by source ID and returns at most two excerpts. The mock quotes the matches. The hosted answer step receives the filtered excerpts in a separate data message. Its output is displayed as text and never routed to tools.

## Stage 1 benchmark

```mermaid
flowchart TD
    CLI[Python CLI] --> Runner[Run smoke suite]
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
    Report --> CLI
```

### Invoice benchmark boundaries

- **Agent** receives a request with a role supplied by the fixture. Only the prompt goes to the provider. Expected answers remain in the benchmark runner.
- **Invoice provider** proposes a fixed lookup for the regression suite. The operations assistant has its own planning and policy-answer interface.
- **AgentShield** evaluates the caller role and requested resource before dispatch. The provider cannot assign a role or execute a tool. A denied attempt generates an informational finding. The demo role is a fixture, not authenticated identity.
- **EvalForge** checks the observed decision and answer independently. A correct refusal passes. An agent that refuses everything fails the authorized case.
- **Reporting** stores each suite as a single JSON record in a SQLite transaction. A database row ID distinguishes identical runs. Deterministic reports exclude timestamps and generated identifiers.

## Trade-offs

A typed report per row keeps a two-case run atomic and easy to inspect. Add indexed case tables when comparison queries need them. The operations assistant keeps traces in memory and can emit JSON to stdout. It uses no database service, embeddings or GPU.
