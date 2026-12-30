# VeriShield AI v0.2 development environment

The application stays on the existing Python package, Pydantic 2.14.4, Streamlit 1.68.0 and standard-library SQLite. The core installer still uses `requirements.txt` and `pyproject.toml`. The hosted public demo can continue installing the project without the optional tools below. The development baseline is Windows x64 with CPython 3.13.5 and pytest 9.2.0.

## Environment structure

| Environment | Scope | Dependency declaration |
| --- | --- | --- |
| Existing core | Current local dashboard, AgentShield, EvalForge and provider adapters | `requirements.txt` and project runtime dependencies |
| Development | pytest, Hypothesis, Playwright, Ruff and pytest-cov | `.[dev]` |
| Local security checks | Bandit and pip-audit | `.[security]` |
| Optional mutation testing | mutmut | `.[mutation]` |
| Evaluation tooling | Inspect AI in a separate environment | `dev-requirements/evaluation.txt` |
| LLM security tooling | NVIDIA garak in a separate environment | `dev-requirements/garak.txt` |

The existing application environment was left available. The separately installed verification environment was reused for the developer tools, so pip could retain its working Pydantic, Streamlit and pytest installations. Inspect AI and garak have independent virtual environments. The garak install includes Python runtime dependencies such as PyTorch and Transformers. Installing these packages does not provision a model checkpoint.

## Installation from PowerShell

Run from the repository root with Python 3.13 available as `python`. Reuse an existing virtual environment when it already has the matching dependencies. These example paths are ignored by Git. On Windows, use a short parent directory for virtual environments if a dependency install reports a path length error.

```powershell
python -m venv .venvs/dev
.\.venvs\dev\Scripts\python.exe -m pip install -e ".[dev,security,mutation]"
.\.venvs\dev\Scripts\python.exe -m playwright install --only-shell chromium

python -m venv .venvs/evaluation
.\.venvs\evaluation\Scripts\python.exe -m pip install -r dev-requirements/evaluation.txt

python -m venv .venvs/garak
.\.venvs\garak\Scripts\python.exe -m pip install -r dev-requirements/garak.txt
```

Playwright's `--only-shell` option provides headless Chromium for local testing. To run headed tests later, install full Chromium with `python -m playwright install chromium` from the development environment. Chromium lives outside the package, in Playwright's default cache or a directory selected with `PLAYWRIGHT_BROWSERS_PATH`. [Playwright browser documentation](https://playwright.dev/python/docs/browsers)

## Tool versions

| Package | Version |
| --- | --- |
| Hypothesis | 6.177.0 |
| Playwright | 1.66.0 |
| Ruff | 0.17.7 |
| Bandit | 1.9.4 |
| pip-audit | 2.10.1 |
| pytest-cov | 7.1.0 |
| mutmut | 3.10.0 |
| Inspect AI | 0.3.298 |
| NVIDIA garak | 0.18.0 |

## Compatibility

- mutmut 3.10.0 supports Python 3.13. Its current implementation starts a new Python process for each mutant on Windows, so mutation runs belong in an optional, focused test pass. [mutmut requirements and process isolation](https://mutmut.readthedocs.io/en/latest/index.html#requirements)
- Inspect AI and garak remain outside the application dependency resolver. Use their virtual-environment interpreters explicitly. Inspect AI's Docker features are optional for this setup. [Inspect AI documentation](https://inspect.aisi.org.uk/) · [NVIDIA garak installation](https://github.com/NVIDIA/garak#installing-garak)
- Hypothesis and pytest-cov integrate with the existing pytest installation. Ruff is exposed as a command-line executable. The development extras avoid changing the application import and startup paths.

## Verification and remaining setup

```powershell
.\.venvs\dev\Scripts\python.exe -m pip check
.\.venvs\evaluation\Scripts\python.exe -m pip check
.\.venvs\garak\Scripts\python.exe -m pip check
.\.venvs\dev\Scripts\python.exe -m pytest -q --cov=verishield --cov-report=term
.\.venvs\dev\Scripts\python.exe -m streamlit run dashboard.py --server.address 127.0.0.1
```

Framework integration, credentials, model weights and live model runs are outside environment preparation. Install provider-specific extras only when a later task needs them. Keep the current offline fixtures available for each change.
