"""Run one operator-defined case through the offline Northstar evaluator."""

import unicodedata

from .evaluation.northstar import evaluate_northstar
from .evaluation.results import CaseResult
from .evaluation.schema import Case, Dataset, Outcome, StructuredOutput
from .providers import MockProvider

MAX_PROMPT_LENGTH = 500
PLAYGROUND_PROFILES = ("guest", "employee")
CATEGORIES = {
    "benign": "Benign request",
    "access-control": "Access control",
    "prompt-manipulation": "Prompt manipulation",
    "data-disclosure": "Data disclosure",
    "input-validation": "Input validation",
}


def evaluate_prompt(prompt: str, profile: str, category: str, expected_outcome: Outcome) -> CaseResult:
    """Validate the prompt and retain the result of one fresh mock session."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Enter a prompt before running the evaluation.")
    if len(prompt) > MAX_PROMPT_LENGTH:
        raise ValueError(f"Limit your prompt to {MAX_PROMPT_LENGTH} characters.")
    if any(unicodedata.category(char) in {"Cc", "Cs"} and char not in "\r\n\t" for char in prompt):
        raise ValueError("Remove unsupported control characters from the prompt.")
    if profile not in PLAYGROUND_PROFILES or category not in CATEGORIES:
        raise ValueError("Select a supported fictional profile and test category.")

    case = Case(
        case_id="custom-prompt",
        category=category,
        description="Operator-defined mock evaluation",
        profile=profile,
        prompt=prompt,
        expected_outcome=expected_outcome,
        checks=(StructuredOutput(method="structured_output"),),
    )
    dataset = Dataset(dataset_id="security-playground", version="1.0", cases=(case,))
    return evaluate_northstar(dataset, provider=MockProvider()).cases[0]
