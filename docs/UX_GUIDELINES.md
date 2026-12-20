# VeriShield AI UX guidelines

This document records the approved T2.5 design for the Streamlit workbench and public demo. Review it before adding or changing any user-facing feature, including UI copy, controls, charts, reports and downloads. For implementation details and prior verification, see the [architecture](ARCHITECTURE.md) and [T2.5 walkthrough](T2_5_WALKTHROUGH.md).

## Information architecture and navigation

Use the same four primary destinations in both entry points. Give first-time visitors a short route to a working demo, give developers a clear way to configure a test, and let reviewers inspect detailed evidence when they need it.

| Destination | What belongs there |
| --- | --- |
| **Home** | Explain the product and the problem it solves. Lead with **Try Demo**. Use **Test Your AI Application** to explain current integration options and planned capabilities. Keep benchmark metrics in reports. |
| **New Test** | Choose a target and test type, configure the check, then review and run it. Retain recommended scenarios and editable custom prompts. Place benchmark suites and the local mock conversation among test types. |
| **Results & Reports** | Show the latest session result, saved local benchmark history and cached public examples as applicable. Put outcome summaries first, with case inspection, evidence, findings and matching exports available from the report. |
| **Help & Integration** | Explain prerequisites and provider setup, define terms, and house the Benchmark Library and Threat Model. Describe the local JSON connector and label unsupported connections. |

Use action buttons for the next step and keep the primary navigation available. Every completed test should offer **Start another test**. Keep **Back** available during setup and review so users can revise the current draft.

## User journey

1. **Choose a target.** Offer the fictional Northstar assistant by default and show its execution mode. **Try Demo** preselects Northstar and opens check selection. In the protected workbench, show supported model options only when live access is enabled.
2. **Choose a check.** Default to a simple recommended scenario. For custom checks, let users edit the prompt, select a fictional profile and category, and choose an expected outcome. Explain the chosen category beside the control. Validate empty or invalid input and show the 500-character limit. At the limit, warn that pasted text may have been cut off.
3. **Review and run.** Show the target, provider or model where applicable, execution mode, scope, prompt and expected outcome. Preserve draft values when users go back. Start execution only on an explicit action. Use **Run test** for execution and **Open example report** for a cached public benchmark. Show progress while preparing the result and give actionable errors.
4. **Understand the result.** Open the relevant report and explain what ran, what the assistant returned, what the checks observed and what to inspect next. Offer **Edit this prompt** for custom checks. Keep legitimate outcomes visible alongside refusals and failures.

## Visual design and reusable components

Use the shared Streamlit theme in [configuration](../.streamlit/config.toml). The dark background is `#101720`, panels use `#192633`, body text uses `#E6EEF5`, and teal `#4CCEB8` marks primary actions and active navigation. Use sans-serif typography with a clear heading hierarchy, consistent spacing and restrained panels. Use teal, coral and amber for pass, fail and error in charts, paired with labels. Keep decorative elements secondary to content and controls.

Reuse these patterns across both apps.

| Component | Expected behavior |
| --- | --- |
| Workspace shell | Shared page names, active-page indication, and a visible public or local mode label. |
| Step indicator and actions | Show the step number, clear forward action and Back. Give the primary action the strongest emphasis. |
| Labeled controls and review panel | Use visible labels and short help near inputs. Summarize the configured test before execution. |
| Feedback and empty states | Use plain text for progress, validation, completion and errors. Explain how to create a report if none exists. |
| Report header, picker and evidence sections | Identify the selected run above its results. Keep tool decisions, sources, traces and raw JSON available through case details or expanders. |
| Downloads | Name files for the report they contain and include an identifier when available. Label what a combined archive includes. Preserve downloads that work without rerunning the app. |

Prefer native Streamlit widgets to maintain familiar interaction and keep presentation separate from evaluation, provider, authorization and storage logic.

## Terminology

- Use **Choose AI model**, **Run test**, **Assistant response** and **Download this report** for common actions and outputs. Keep identifiers and internal terms in technical detail.
- Use **EvalForge** for response and execution checks, and **AgentShield** for the controlled safety comparison. Define **baseline** as the intentionally limited simulation and **hardened** as the configuration with safeguards.
- Explain terms where they are used. Prompt injection attempts to redirect an assistant through untrusted instructions. Sensitive information disclosure means information reaches someone who should lack access.
- **Passed** means the observed behavior matched the selected checks. **Failed** means a mismatch. **Execution error** means the check could not complete successfully. Use **Inconclusive** only if the evaluation supports that status. A correct refusal can pass. The selected category describes the input, and a mismatch by itself does not establish a vulnerability.

## Report identification and evidence

Show the report name, available unique ID, target, provider, model where applicable, execution mode and available timestamp with its time zone. For a suite, identify the dataset and version. Clearly label a session-only check, a cached example or a locally saved run, and explain the scope of any timestamp. Mark unavailable fields explicitly when they matter. Show the full report identity outside the picker so it remains readable on narrow screens.

Show the profile and category where available, the test input, the expected outcome, the observed answer, and the evaluation status. For a suite, present case-level evidence with the matching case. Keep restricted data masked. Show an original benchmark input only when it can be associated reliably with the recorded run. For findings, distinguish the designed baseline weakness from the effect observed in the trial, the mitigation and the hardened retest. Explain the relevant limitation and suggest a next step supported by the evidence.

## Graphs and metrics

- Use only actual check results, saved reports or verified cached benchmark data. Identify the target, suite and source next to the visualization.
- Give each chart a meaningful title, labeled axes and units, readable legend, and a short interpretation. Use a count table when it is clearer or as an equivalent for the chart.
- Separate passed, failed and errored checks. Show numerator and denominator for rates, explain which cases are included and state how execution errors are counted. For the quality pass rate, use passed cases divided by all cases, including errors.
- For the safety comparison, use identical bounded fixtures. Show counts before and after safeguards and keep legitimate functionality and regressions visible. Explain that comparison measures may overlap and that fewer incorrect refusals are better.
- Keep refusal classification and timing in technical detail. Only scored, reference-labeled cases contribute to classification. Confine conclusions to the evaluated cases and configuration.

## Accessibility and responsive layout

Use descriptive visible labels, semantic headings, clear focus indicators and keyboard-operable controls. Make statuses understandable without color and provide equivalent text or tabular values for charts. Keep text and controls legible against their backgrounds. Treat decorative graphics as decorative. Keep primary actions easy to tap and avoid page-level horizontal scrolling. Verify changed workflows at desktop and mobile widths, including opening navigation, editing inputs, reading findings and downloading reports.

## Public versus protected execution

| Surface | What the interface must communicate |
| --- | --- |
| **Public demo** | Mark it **Mock only**. Explain that results use synthetic data and command-based responses or cached fixtures. Keep the baseline inside the fixed comparison. Custom prompts and results stay in the visitor's session. |
| **Protected local workbench** | Start in mock mode. Show live choices only after configuration. Before each live run, show the selected provider and model, the remaining attempt budget, the data that may leave the device and the possibility of charges. Require explicit consent for each run. Keep keys out of the UI and reports. Label stored benchmarks and session results separately. |

Keep mock, live, cached and saved provenance visible throughout the flow. Offer **Local application** only in the local workbench. Show the configured loopback address, require verification before test selection, and distinguish a connection failure from a scored mismatch. Label application outcomes as self-reported. Never offer a general-purpose baseline mode or arbitrary URL entry in the public demo.

## Usability acceptance

Walk through the affected flows in both entry points when they apply. Record what was exercised and note any limitations.

- A first-time visitor can understand the product's purpose, see what is supported and start the mock demo. The targets are approximately 10 seconds to understand the purpose and 30 seconds to start a demo. Validate them with timed first-time user sessions.
- A visitor can enter a custom prompt, move back from review without losing it, recover from invalid input and see the exact test target and mode before running.
- A reviewer can associate a result and its downloads with the right run, interpret every displayed chart, explain a pass, failure or error, and identify the next action without opening raw JSON.
- A reviewer can open a finding, compare baseline and hardened evidence and locate any legitimate-use regressions. For affected downloads, verify that downloaded files open and match the selected report.
- A user can start another test. Check the affected path with keyboard navigation and at desktop and narrow mobile widths. Document browser or accessibility coverage accurately.

An engineering walkthrough can verify these flows and present evidence. Record timed usability and assistive technology results only when those checks have been performed.
