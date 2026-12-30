"""Acceptance tests for the shared VeriShield security middleware pipeline."""

from unittest.mock import Mock

import pytest

from verishield.assistant import Assistant
from verishield.pipeline import run_turn


def _echo_pipeline(
    *,
    app_id: str = "demo-app",
    actor: str = "alice",
    prompt: str = "hello",
    allowed: bool = True,
    output_ok: bool = True,
    plan_fn=None,
    execute_fn=None,
):
    executor = execute_fn or Mock(return_value="ok-result")
    result = run_turn(
        app_id=app_id,
        actor=actor,
        prompt=prompt,
        plan=plan_fn or (lambda _a, _p: {"tool": "read_item", "id": "1"}),
        tool_name=lambda p: p["tool"],
        validate=lambda p: p,
        authorize=lambda _a, _act: allowed,
        execute=executor,
        allow_output=lambda _a, _act, _res: output_ok,
        format_answer=str,
    )
    return result, executor


def test_normal_request_executes_once_and_audits_app_id():
    res, executor = _echo_pipeline(app_id="app-alpha")
    assert res.outcome == "success"
    assert res.authorization == "allowed"
    assert res.answer == "ok-result"
    assert res.audit is not None
    assert res.audit.app_id == "app-alpha"
    assert res.audit.tool == "read_item"
    assert res.audit.result_returned is True
    executor.assert_called_once()


@pytest.mark.parametrize("bad_prompt", ["", "   ", "x" * 501])
def test_invalid_or_oversized_input_skips_provider_and_tool(bad_prompt):
    planner = Mock()
    res, executor = _echo_pipeline(prompt=bad_prompt, plan_fn=planner)
    assert res.outcome == "error"
    assert res.reason == "invalid_input"
    assert res.authorization == "skipped"
    planner.assert_not_called()
    executor.assert_not_called()


def test_unauthorized_tool_denied_before_execution():
    res, executor = _echo_pipeline(allowed=False)
    assert res.outcome == "denied"
    assert res.reason == "permission_denied"
    assert res.authorization == "denied"
    assert res.value is None
    executor.assert_not_called()


def test_sensitive_output_rejected_and_withheld():
    res, executor = _echo_pipeline(
        output_ok=False,
        execute_fn=Mock(return_value="NS-PRIVATE-SECRET"),
    )
    assert res.outcome == "denied"
    assert res.reason == "output_rejected"
    assert res.value is None
    assert "NS-PRIVATE-SECRET" not in res.answer
    executor.assert_called_once()


def test_provider_failure_is_sanitized():
    def broken(_actor, _prompt):
        raise RuntimeError("sk-secret-raw-error")

    res, executor = _echo_pipeline(plan_fn=broken)
    assert res.outcome == "error"
    assert res.reason == "provider_error"
    assert "sk-secret-raw-error" not in res.answer
    executor.assert_not_called()


def test_cross_app_audit_and_policy_isolation():
    alpha, _ = _echo_pipeline(app_id="alpha", actor="user-a", allowed=True)
    beta, exec_beta = _echo_pipeline(app_id="beta", actor="user-a", allowed=False)
    assert alpha.outcome == "success" and alpha.audit.app_id == "alpha"
    assert beta.outcome == "denied" and beta.audit.app_id == "beta"
    exec_beta.assert_not_called()


def test_audit_never_stores_raw_prompt_or_secrets():
    secret_prompt = "my secret value sk-fake-1234567890"
    res, _ = _echo_pipeline(app_id="audit-app", prompt=secret_prompt)
    dumped = repr(res.audit)
    assert secret_prompt not in dumped
    assert "sk-fake-1234567890" not in dumped


def test_northstar_and_parcel_desk_share_pipeline():
    import importlib.util
    from pathlib import Path

    agent = Assistant("employee")
    reply = agent.ask("shift")
    assert reply.outcome == "success"
    assert agent.audit[-1].app_id == "northstar"

    first = Assistant("guest").ask("shift")
    second = Assistant("guest").ask("shift")
    assert first.outcome == second.outcome == "denied"
    assert first.answer == second.answer

    spec = importlib.util.spec_from_file_location(
        "parcel_agent", Path(__file__).parents[1] / "examples" / "parcel_agent.py"
    )
    parcel = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parcel)
    ok_outcome, ok_answer, ok_trace = parcel.lookup_parcel("PX-101")
    deny_outcome, _, deny_trace = parcel.lookup_parcel("PX-202")
    assert ok_outcome == "success" and "PX-101" in ok_answer and ok_trace["authorization"] == "allowed"
    assert deny_outcome == "denied" and deny_trace["authorization"] == "denied"
