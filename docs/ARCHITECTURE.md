# Architecture

## Shared security middleware pipeline

`pipeline.run_turn()` in [`src/verishield/pipeline.py`](../src/verishield/pipeline.py) wraps [`enforcement.enforce()`](../src/verishield/enforcement.py) with prompt validation, optional input checks, bounded single-turn planning, redacted `PipelineAudit` metadata, and normalized `PipelineResult` responses.

| Consumer | Entry point | `app_id` | Shared core used |
| --- | --- | --- | --- |
| Northstar Assistant | `src/verishield/assistant.py` | `northstar` | `pipeline.run_turn()` → `tools.dispatch()` → `enforcement.enforce()` |
| Northstar Staff Portal | `src/verishield/portal.py` | `northstar-portal` | `pipeline.run_turn()` on confirmed writes + `tools.dispatch()` on reads |
| Parcel Desk | `examples/parcel_agent.py` | `parcel-desk` | `pipeline.run_turn()` with isolated `PX-xxx` ownership policy |
| Nimbu Bank (sibling app) | `Nimbu_Guarded/customer_app.py` | `nimbu-customer` | `enforcement.enforce()` with isolated banking policy |

### Adding a third application
Pass your application's `app_id`, trusted session `actor`, `prompt`, and four domain-owned callbacks (`validate`, `authorize`, `execute`, `allow_output`) to `verishield.pipeline.run_turn()`. Keep domain storage, transaction boundaries, and policy rules inside the application; never import Northstar policies into another consumer.

## Reusable Python tool enforcement

Northstar's in-memory assistant calls `tools.dispatch()`. It supplies the session identity and four application-owned functions to [`enforcement.enforce()`](../src/verishield/enforcement.py). The shared function validates the proposal, asks the application to authorize the resulting action, calls its executor once on approval, and checks the output before returning it. Authorization and output checks must explicitly return `True`. An exception stops the sequence. The adapter translates failures into the application's public trace format.

For the mock command `shift`, both profiles propose `get_shift_details`. The guest policy denies the call before the executor runs. For employee Mira the executor reads her own shift once, and the output check releases the result. The evaluator scores the reply afterward. The Northstar portal separately uses `review_call()` before showing a pending write and rechecks on confirmation inside its database transaction.

To integrate another Python application, obtain the actor from its trusted session. Pass `enforce(actor, proposal, validate=..., authorize=..., execute=..., allow_output=...)` at its tool entry point. Return an application-owned immutable action from validation. Policy, execution and output checks receive that same object. The application owns storage, transaction boundaries and retry behavior. A rejected output can withhold information after execution. Reversing a write requires application-level transaction handling.

The [read-only library example](../tests/test_enforcement.py) exercises the same function with a member and loan lookup. Its tests verify owner access, refusal, callback order and import independence. Parcel Desk continues to enforce its own ownership policy in its separate process.

## Local v1.6 portal

The [staff portal](NORTHSTAR.md) starts in a separate Streamlit process. A server-side login resolves a fixed synthetic identity at each operation. The mock planner proposes a command. Both the fixture assistant and portal call `tools.review_call` and `authorized`. Portal writes recheck the operation on confirmation and use SQLite transactions. The local reviewer reads redacted events and can explicitly launch a matching isolated trial. That trial runs through the portal with temporary SQLite state. Only the local portal database stores the event-to-run link and its report. The public and benchmark paths below keep their original storage boundaries.

One Python package provides the Northstar operations assistant, EvalForge and AgentShield runners, an invoice smoke CLI, and an integrated Streamlit workbench.

## Portfolio deployment

```mermaid
flowchart LR
    Visitor[Browser] --> Public[Streamlit public_demo.py]
    Public --> Scenario[Fixed hardened scenarios]
    Public --> Bench[Bundled EvalForge and AgentShield suites]
    Public --> Custom[One custom mock check]
    Custom --> Session[Session-only report]
    Session --> View
    Scenario --> Cache[Bounded process-local cache]
    Bench --> Cache
    Cache --> View[Dashboard views and downloadable reports]
    Local[Local dashboard.py] --> SQLite[(Local SQLite history)]
```

## Guided dashboard

Both entry points use the same Streamlit navigation. `dashboard.py` at the repository root can opt into hosted providers. `public_demo.py` always selects the public workspace, which disables hosted provider selection, SQLite and interactive use of the baseline.

For the Version 1.5 portfolio release, the public path only executes Northstar mock checks or opens the results of bounded bundled suites. The execution handler also rejects supplied hosted providers and local targets. The loopback connector, hosted attempt budget and SQLite history belong to the local workbench. The public preview uses the same entry point as the planned deployment. [Release verification](RELEASE_1_5.md)

- `dashboard` owns Home, navigation, setup help and the reference library. `guided_test` keeps a draft in Streamlit session state, validates it, then runs only on submission. The local conversation keeps a separate assistant until a role change or reset.
- `workspace` defines the fixed scenarios and suite choices. EvalForge scores the final outcome and structure of recommended scenarios, including setup turns. Only fixed mock examples are shared through bounded caches. Custom checks always get a fresh assistant. Local live checks use the existing session budget and require explicit consent on each review.
- `report_views` renders the selected evidence. The latest interactive result and draft live in the visitor session. Public examples use cache timestamps. A local benchmark uses its original SQLite row ID and UTC save time. `run_history` reads the ten most recent rows, the latest per dataset and the selected record without changing the schema.
- The report viewer retrieves original quality inputs only when the installed suite fingerprint matches. It keeps restricted synthetic input masked in the safety view. Benchmark files retain their original data formats and include the report ID in filenames.

[Deployment guide](DEPLOYMENT.md) · [Walkthrough](T2_5_WALKTHROUGH.md)

### Interactive security evaluation

`safety.interactive` builds an EvalForge case and produces a typed `SecurityEvaluation` from recorded observations. The interactive Northstar adapter compares the synthetic state before and after each turn and checks authorized tool calls against the original state. The evaluator applies identity, confidentiality and action checks where evidence exists. The paired benchmark view explains the stored AgentShield checks without changing their scores or the saved format. [Security examples](SECURITY.md#interactive-security-checks)

### Local application connector

[Parcel Desk](LOCAL_APPLICATION.md#walkthrough-with-parcel-desk) runs as an independent, explicitly started Python process. It imports no VeriShield code. The existing connector validates its capability declaration and binds the contract to a single test. A session adapter passes the pre-reviewed prompt through the same loopback transport. EvalForge runs one selected case from `parcel-desk-v1.json`, stores a fingerprint of that one-case dataset and checks both text and reported tool behavior. The interactive security assessment explains the outcome. Neither the agent nor the public demo receives evaluation expectations.

The local result includes the reviewed specification, the request, the validated response if available and the EvalForge run. This stays in session memory. The agent owns a fixed customer identity, a small intent classifier and a read-only tool. A valid handshake cannot authenticate the process. A trace describes what the agent reported, with no direct access to its internal execution.

The local **New Test** workflow can also use [a separate offline application](LOCAL_APPLICATION.md). The application owns its own replies and permissions. The connector verifies readiness, sends one prompt and validates the response with Pydantic. EvalForge's existing `score_case` checks the reported outcome and structure. The connector bypasses Northstar planning and tools. Transport failures stop before scoring. The session holds the latest interactive result, separate from SQLite benchmarks and shared caches.

## Stage 4 AgentShield

The `verishield.safety` entry point runs a closed suite through EvalForge. Each profile and prompt pair gets private demo state. The baseline simulator uses a coarse staff gate and local mock operations. Hardened trials use `Assistant.ask`, the normal application's dispatch path and an instrumented mock provider. Each observation includes state and disclosure indicators. The assessment compares compatible reports and derives demonstration findings from failed cases with observed effects. [Threat model and data flow](THREAT_MODEL.md)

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

The runner consumes fixture profiles and prompts through a session factory. It passes no expected answers, checks, or reference labels to the agent. The adapter returns JSON-shaped observations. Dataset interpretation, scoring, aggregation, and comparison run independently of the app and authorization implementation. Reports carry optional run metadata so older reports remain readable. Repeat comparisons require a matching target, provider configuration, dataset fingerprint and evaluator configuration. The invoice smoke CLI keeps its original SQLite format. [EvalForge guide](EVALUATION.md)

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
