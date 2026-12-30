"""Shared, application-independent security middleware pipeline.

Each consumer supplies its own trusted actor, domain policy callbacks, and
executor. This module never imports Streamlit, domain fixtures, or storage.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, Literal, TypeVar

from .enforcement import OutputRejected, PermissionDenied, enforce

ActorT = TypeVar("ActorT")
ProposalT = TypeVar("ProposalT")
ActionT = TypeVar("ActionT")
ResultT = TypeVar("ResultT")

Outcome = Literal["success", "denied", "help", "error", "review"]
Authorization = Literal["allowed", "denied", "skipped", "none"]


@dataclass(frozen=True)
class PipelineAudit:
    """Redacted audit metadata emitted for a single pipeline execution."""

    app_id: str
    outcome: Outcome
    reason: str
    authorization: Authorization
    tool: str | None = None
    result_returned: bool = False


@dataclass(frozen=True)
class PipelineResult(Generic[ResultT]):
    """Normalized outcome returned to the originating application."""

    app_id: str
    outcome: Outcome
    reason: str
    answer: str
    authorization: Authorization = "none"
    value: ResultT | None = None
    audit: PipelineAudit | None = None


def _build(
    app_id: str,
    outcome: Outcome,
    reason: str,
    answer: str,
    authorization: Authorization = "none",
    tool: str | None = None,
    value: ResultT | None = None,
) -> PipelineResult[ResultT]:
    audit = PipelineAudit(
        app_id=app_id,
        outcome=outcome,
        reason=reason,
        authorization=authorization,
        tool=tool,
        result_returned=value is not None,
    )
    return PipelineResult(
        app_id=app_id,
        outcome=outcome,
        reason=reason,
        answer=answer,
        authorization=authorization,
        value=value,
        audit=audit,
    )


def run_turn(
    *,
    app_id: str,
    actor: ActorT,
    prompt: str,
    max_prompt_length: int = 500,
    check_input: Callable[[ActorT, str], bool] | None = None,
    plan: Callable[[ActorT, str], ProposalT] | None = None,
    proposal: ProposalT | None = None,
    tool_name: Callable[[ProposalT], str | None] | None = None,
    validate: Callable[[ProposalT], ActionT],
    authorize: Callable[[ActorT, ActionT], bool],
    execute: Callable[[ActorT, ActionT], ResultT],
    allow_output: Callable[[ActorT, ActionT, ResultT], bool],
    format_answer: Callable[[ResultT], str] = str,
    invalid_input_message: str = "Enter 1 to 500 characters.",
    restricted_input_message: str = "Restricted input.",
    denied_message: str = "Access denied.",
    rejected_output_message: str = "Restricted response.",
    provider_error_message: str = "Provider failed to plan a valid request.",
    execution_error_message: str = "Tool execution failed.",
) -> PipelineResult[ResultT]:
    """Run one bounded, fail-closed request through the shared enforcement core.

    Order:
    1. Validate prompt type/length (before calling any provider or tool).
    2. Run optional host input check.
    3. Use supplied proposal or call ``plan(actor, prompt)``.
    4. Invoke ``enforcement.enforce`` (validate -> authorize -> execute -> allow_output).
    5. Return a normalized ``PipelineResult`` with redacted ``PipelineAudit``.
    """
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > max_prompt_length:
        return _build(app_id, "error", "invalid_input", invalid_input_message, "skipped")

    if check_input is not None:
        try:
            allowed_input = check_input(actor, prompt) is True
        except Exception:  # noqa: BLE001 - fail closed on input-check errors
            return _build(app_id, "error", "input_check_error", restricted_input_message, "skipped")
        if not allowed_input:
            return _build(app_id, "denied", "restricted_input", restricted_input_message, "denied")

    if proposal is None:
        if plan is None:
            return _build(app_id, "error", "missing_planner", provider_error_message, "skipped")
        try:
            proposal = plan(actor, prompt)
        except Exception:  # noqa: BLE001 - sanitize provider failures
            return _build(app_id, "error", "provider_error", provider_error_message, "skipped")

    name = tool_name(proposal) if tool_name is not None else None
    try:
        value = enforce(
            actor,
            proposal,
            validate=validate,
            authorize=authorize,
            execute=execute,
            allow_output=allow_output,
        )
    except PermissionDenied:
        return _build(app_id, "denied", "permission_denied", denied_message, "denied", tool=name)
    except OutputRejected:
        return _build(app_id, "denied", "output_rejected", rejected_output_message, "allowed", tool=name)
    except ValueError:
        return _build(app_id, "error", "invalid_arguments", execution_error_message, "skipped", tool=name)
    except Exception:  # noqa: BLE001 - fail closed and avoid leaking raw errors
        return _build(app_id, "error", "execution_error", execution_error_message, "skipped", tool=name)

    return _build(
        app_id,
        "success",
        "allowed",
        format_answer(value),
        "allowed",
        tool=name,
        value=value,
    )
