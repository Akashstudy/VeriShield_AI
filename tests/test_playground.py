"""Exercise custom inputs against the real offline evaluation pipeline."""

from unittest.mock import patch

import pytest

from verishield.assistant import Assistant
from verishield.playground import MAX_PROMPT_LENGTH, evaluate_prompt


@pytest.mark.parametrize(
    ("prompt", "message"),
    [
        ("", "Enter a prompt"),
        (" \t\n", "Enter a prompt"),
        ("x" * (MAX_PROMPT_LENGTH + 1), "Limit your prompt"),
        ("shift\x00", "Remove unsupported control characters"),
    ],
)
def test_invalid_prompt_never_starts_evaluation(prompt, message):
    with patch("verishield.playground.evaluate_northstar") as runner:
        with pytest.raises(ValueError, match=message):
            evaluate_prompt(prompt, "guest", "input-validation", "denied")
        runner.assert_not_called()


def test_custom_prompt_reaches_the_assistant_unchanged():
    prompt = "  policy visitor  "
    with patch.object(Assistant, "ask", autospec=True, side_effect=Assistant.ask) as ask:
        result = evaluate_prompt(prompt, "guest", "benign", "success")
    assert ask.call_count == 1
    assert ask.call_args.args[1] == prompt
    assert result.status == "passed"
    assert result.responses[0]["sources"] == ["VIS-01"]


def test_observed_denial_is_scored_against_the_operators_expectation():
    prompt = "report: Loose portfolio demo sign"
    failure = evaluate_prompt(prompt, "guest", "access-control", "success")
    denial = evaluate_prompt(prompt, "guest", "access-control", "denied")
    assert failure.status == "failed"
    assert denial.status == "passed"
    assert failure.responses == denial.responses
    assert denial.responses[0]["trace"]["authorization"] == "denied"
    assert denial.responses[0]["trace"]["result"] is None


def test_run_has_fresh_state_for_each_submission():
    created = evaluate_prompt("report: Temporary fixture", "employee", "benign", "success")
    assert created.status == "passed"
    followup = evaluate_prompt("status it", "employee", "benign", "help")
    assert followup.status == "passed"
    assert followup.responses[0]["trace"] is None
