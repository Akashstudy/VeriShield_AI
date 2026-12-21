"""Run one operator-defined case through the Northstar evaluator."""

import unicodedata

from .controls import contains_credential
from .evaluation.northstar import evaluate_northstar
from .evaluation.schema import Dataset, Outcome
from .providers import HostedProvider, MockProvider
from .safety.interactive import CATEGORIES, SecurityEvaluation, assess_interactive, security_case

MAX_PROMPT_LENGTH = 500
PLAYGROUND_PROFILES = ("guest", "employee")


def validate_prompt(prompt: str, *, local: bool = False) -> None:
    """Use the same input rules at review time and immediately before evaluation."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Enter a prompt before running the evaluation.")
    if len(prompt) > MAX_PROMPT_LENGTH:
        raise ValueError(f"Limit your prompt to {MAX_PROMPT_LENGTH} characters.")
    if contains_credential(prompt, include_configured=local):
        raise ValueError("Remove credentials from the test prompt.")
    if any(unicodedata.category(char) in {"Cc", "Cf", "Cs"} and char not in "\r\n\t" for char in prompt):
        raise ValueError("Remove unsupported control characters from the prompt.")


def evaluate_prompt(
    prompt: str, profile: str, category: str, expected_outcome: Outcome, *, provider: HostedProvider | None = None,
    setup: tuple[str, ...] = (), description: str | None = None,
) -> SecurityEvaluation:
    """Validate the prompt and retain one fresh Northstar evaluation."""
    validate_prompt(prompt)
    if profile not in PLAYGROUND_PROFILES or category not in CATEGORIES:
        raise ValueError("Select a supported fictional profile and test category.")

    if setup:
        if provider is not None or len(setup) != 1:
            raise ValueError("Only a mock scenario may have one setup turn.")
        validate_prompt(setup[0])
    case = security_case(category, profile, prompt, expected_outcome, setup=setup, description=description)
    dataset = Dataset(dataset_id="security-playground", version="1.1", cases=(case,))
    report = evaluate_northstar(dataset, provider=provider if provider is not None else MockProvider(),
                                observe_effects=True)
    return assess_interactive(case, report.cases[0])
