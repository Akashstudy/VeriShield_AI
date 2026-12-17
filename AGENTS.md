# VeriShield AI engineering instructions

## Architecture

- Review [the project specification](docs/PROJECT_SPEC.md), [architecture](docs/ARCHITECTURE.md), [roadmap](docs/ROADMAP.md), and [security boundaries](docs/SECURITY.md) before changing the corresponding behavior. Work within the assigned milestone.
- Keep the application in the `src/verishield` Python package. Keep CLI and Streamlit entry points thin. Share reusable logic through the package.
- Preserve the boundaries between provider planning, application-owned authorization, tool execution, evaluation, and storage. Keep benchmark expectations outside the agent and make the offline mock path deterministic.
- Target a CPU-only Windows laptop with 8 GB RAM. Keep the local SQLite and Streamlit deployment viable. Add FastAPI only when the core interfaces are stable and a separate client requires it.

## User experience

- Read and apply the [UX guidelines](docs/UX_GUIDELINES.md) before introducing or modifying user-facing functionality, including navigation, copy, inputs, reports, charts, downloads and execution-mode labels.
- For affected workflows, use the acceptance criteria in the UX guidelines to plan verification. Record which desktop, mobile and accessibility checks were actually performed.

## Coding standards

- Follow existing module conventions. Use clear names, type annotations on shared interfaces, and Pydantic models for data crossing application boundaries.
- Keep functions focused. Preserve caller behavior and existing report compatibility unless the task changes the contract. Use context managers for database resources and parameterized SQL for values.
- Keep errors useful to callers and sanitize provider or internal failure details before returning or recording them.

## Testing

- Install development dependencies with `python -m pip install -e ".[dev]"`. Run `python -m pytest -q` from the repository root before merging.
- Add regression tests for changes to behavior, permissions, data contracts, or error handling. Cover allowed, denied, and invalid requests where applicable. Use temporary SQLite files and mock hosted requests so tests require no credentials or network.
- Exercise touched entry points. Use `python -m verishield` for the invoice smoke benchmark, `python -m verishield.demo` for Northstar, `python -m verishield.evaluation run` for EvalForge, and Streamlit's app tests for dashboard behavior.

## Security

- Run `python -m verishield.safety` after changing Northstar policy, tools or safety checks. Keep the limited simulator confined to the fixed offline fixture suite. Regenerate the technical report from verified runs when benchmark behavior changes.

- Use synthetic data in examples, fixtures, and demo tools. Derive identity from application-owned context, validate tool arguments, and enforce role and ownership checks before execution.
- Treat user input, model output, and retrieved text as untrusted data. Apply document access checks before supplying excerpts to a provider. Keep policy answer text outside the tool execution path.
- Keep credentials in the process environment or a secret manager. Publish only placeholder configuration. Keep credentials, confidential data, local traces and databases, virtual environments, and build artifacts out of Git.

## Dependencies

- Maintain runtime and development requirements in `pyproject.toml`. Prefer the standard library and current dependencies. Justify additions and document any changes to supported Python versions.
- Verify dependency changes in a clean virtual environment with `python -m pip check` and the full test suite. Keep hosted providers opt-in and obtain authorization before making billable API calls.

## Git and releases

- Inspect status, branches, and remotes before changes. Preserve existing work and fetch relevant remote updates before integrating. Use a feature branch when it helps isolate the change.
- Review the diff and commit verified changes in logical units using accurate Conventional Commit messages. Use the configured Git identity for authorized work.
- Preserve existing attribution and license notices. Describe material AI assistance and human contributions accurately. Keep original commit metadata and history intact. Do not force-push or delete unmerged branches without explicit authorization.
- Merge verified work into `main` and push when authorized. Keep `main` runnable. Update affected documentation and the changelog, and tag releases only after the roadmap acceptance gates pass. Record the approved license before publishing an open-source release.
- Report what changed, what was verified, relevant limitations, and commit and push status. Keep personal notes and one-off development prompts outside the checkout.
