"""In-process enforcement for host-owned tools. Only the host supplies callbacks."""

from collections.abc import Callable
from typing import TypeVar

Actor = TypeVar("Actor")
Proposal = TypeVar("Proposal")
Action = TypeVar("Action")
Result = TypeVar("Result")


class PermissionDenied(Exception):
    """The host did not explicitly authorize the validated action."""


class OutputRejected(Exception):
    """The host did not approve release of the result."""


def enforce(
    actor: Actor,
    proposal: Proposal,
    *,
    validate: Callable[[Proposal], Action],
    authorize: Callable[[Actor, Action], bool],
    execute: Callable[[Actor, Action], Result],
    allow_output: Callable[[Actor, Action, Result], bool],
) -> Result:
    """Validate once, then use the same host-owned action for every subsequent check.

    Validation and policy exceptions stop execution. An output failure withholds
    the result after execution. The host owns transactions and error rendering.
    """
    action = validate(proposal)
    if authorize(actor, action) is not True:
        raise PermissionDenied
    result = execute(actor, action)
    if allow_output(actor, action, result) is not True:
        raise OutputRejected
    return result
