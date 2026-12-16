# VoiceGuard AI repository instructions

Apply this workflow at every development stage.

## Engineering constraints

- Read `docs/PROJECT_SPEC.md`, `docs/ARCHITECTURE.md` and `docs/ROADMAP.md`. Work only on the assigned stage and stop after verification.
- Keep one readable Python package for an 8 GB CPU-only Windows laptop. Prefer type hints, Pydantic models, SQLite, Streamlit and pytest. Defer FastAPI until the core is stable.
- Prioritize AgentShield safety work (roughly 65%) alongside EvalForge evaluation work (35%). Use synthetic data and keep the mock path deterministic and offline.
- Enforce authorization in application code before tool use. Keep benchmark expectations outside the agent. Test permitted and denied requests.
- Install with `python -m pip install -e ".[dev]"`. Run `python -m pytest` and `python -m voiceguard` from the repository root. Verify dashboard changes with Streamlit.

## GitHub setup

- Verify Git and GitHub CLI availability, GitHub authentication, and the configured Git username and email.
- Use the authorized personal GitHub account `Akashstudy` and the user's configured Git identity. Avoid unnecessary changes to global Git configuration.
- If sign-in is required, guide the user through the secure sign-in flow. Never request passwords, tokens, or API secrets in chat or put them in source code.
- Create `Akashstudy/voiceguard-ai` only when the repository does not already exist and the user has authorized creation. Connect the local project to the verified repository and inspect its branches, commits, and remotes.

## Development workflow

1. Inspect repository status and preserve existing work.
2. Fetch or pull relevant remote changes where appropriate.
3. Use a feature branch when appropriate and avoid unnecessary branches.
4. Implement the assigned functionality.
5. Run relevant automated tests and fix issues they reveal.
6. Review the Git diff and update relevant documentation.
7. Commit each verified logical milestone throughout development using an accurate Conventional Commit message. Use `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `security`, or `ci` for the corresponding change.
8. Merge verified features into `main` when authorized and delete merged feature branches where appropriate. Keep `main` clean, stable, and deployable.
9. Push completed changes to GitHub when authorized.
10. Report files changed, completed functionality, tests run, commit hashes, current branch, push status, known issues, and the recommended next step.

Never present broken functionality as a completed release. Preserve legitimate authorship attribution and license notices. Never fabricate commit dates, development history, contributions, or authorship. Do not force-push, rewrite existing history, or delete unmerged branches without explicit approval.

## Releases

Maintain `CHANGELOG.md` and apply version tags when the corresponding acceptance criteria are met.

- `v0.1.0` — Functional MVP
- `v0.2.0` — Resume-ready Safety and Evaluation platform
- `v0.3.0` — Advanced AI Safety enhancements
- `v0.4.0` — Advanced AI Evaluation enhancements
- `v1.0.0` — Stable advanced platform

## Repository quality

Maintain a professional README, architecture documentation, automated tests, screenshots of actual functionality, installation and deployment instructions, a roadmap, security documentation, a learning guide, an interview preparation guide, and an appropriate open-source license. Keep feature descriptions accurate.

Never commit API keys, access tokens, credential-bearing `.env` files, virtual environments, cache files, unnecessary generated artifacts, or confidential information.
