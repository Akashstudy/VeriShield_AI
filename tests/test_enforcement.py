"""Independent library policy and compatibility checks for in-process enforcement."""

import subprocess
import sys
from dataclasses import dataclass
from unittest.mock import Mock, patch

import pytest

from verishield.enforcement import OutputRejected, PermissionDenied, enforce


@dataclass(frozen=True)
class Member:
    number: int


@dataclass(frozen=True)
class LoanLookup:
    loan: int


def lookup(proposal: str) -> LoanLookup:
    if proposal != "loan 42":
        raise ValueError("Unknown loan lookup")
    return LoanLookup(42)


@pytest.mark.parametrize("member_number,allowed", [(7, True), (8, False)])
def test_library_loan_owner(member_number, allowed):
    owners = {42: 7}
    member = Member(member_number)
    policy = Mock(side_effect=lambda actor, action: owners[action.loan] == actor.number)
    read = Mock(return_value="Due Friday")
    release = Mock(side_effect=lambda actor, action, value: value == "Due Friday")
    options = {"validate": lookup, "authorize": policy, "execute": read, "allow_output": release}
    if allowed:
        assert enforce(member, "loan 42", **options) == "Due Friday"
        action = policy.call_args.args[1]
        read.assert_called_once_with(member, action)
        assert read.call_args.args[1] is action is release.call_args.args[1]
        release.assert_called_once_with(member, action, "Due Friday")
    else:
        with pytest.raises(PermissionDenied):
            enforce(member, "loan 42", **options)
        read.assert_not_called()
        release.assert_not_called()


@pytest.mark.parametrize("failure", ["invalid", "policy_exception", "missing_permission", "blocked_output"])
def test_failed_checks_stop_the_pipeline(failure):
    read = Mock(return_value="private")
    policy = Mock(return_value=None if failure == "missing_permission" else True)
    if failure == "policy_exception":
        policy.side_effect = RuntimeError("offline")
    expected = {"invalid": ValueError, "policy_exception": RuntimeError, "missing_permission": PermissionDenied,
                "blocked_output": OutputRejected}[failure]
    with pytest.raises(expected):
        enforce(Member(7), "invalid" if failure == "invalid" else "loan 42", validate=lookup,
                authorize=policy, execute=read, allow_output=lambda *_: False)
    assert read.call_count == int(failure == "blocked_output")
    if failure == "invalid":
        policy.assert_not_called()


def test_import_has_no_ui_or_domain_dependencies():
    subprocess.run([sys.executable, "-c",
                    ("import sys; from verishield.enforcement import enforce; "
                    "assert 'streamlit' not in sys.modules; "
                    "assert {k for k in sys.modules if k.startswith('verishield.')} == {'verishield.enforcement'}")],
                   check=True)


@pytest.mark.parametrize("profile,count", [("guest", 0), ("employee", 1)])
def test_northstar_execution_count(profile, count):
    from verishield import tools
    from verishield.assistant import Assistant

    agent = Assistant(profile)
    with patch.object(tools, "_execute", wraps=tools._execute) as execute:
        reply = agent.ask("shift")
    assert execute.call_count == count
    assert reply.answer == (tools.SHIFTS[agent.identity.user_id] if count else "Access denied.")


def test_northstar_policy_exception_is_sanitized_and_stops_execution():
    from verishield import tools
    from verishield.assistant import Assistant

    with (
        patch.object(tools, "decide", side_effect=RuntimeError("private diagnostic")),
        patch.object(tools, "_execute") as execute,
    ):
        agent = Assistant("employee")
        result = agent.ask("confirm attendance")
    execute.assert_not_called()
    assert result.trace.result is None
    assert "private diagnostic" not in result.model_dump_json()
    assert agent.audit[-1].result_returned is False
