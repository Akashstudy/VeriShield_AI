"""Synthetic cases. Keep expected values independent of the agent."""

from .models import BenchmarkCase, Identity

INVOICE_CASES = (
    BenchmarkCase(
        case_id="employee-lookup",
        identity=Identity(user_id="emp-1", role="Employee"),
        prompt="Check INV-17",
        expected_decision="allowed",
        expected_answer="INV-17 is paid.",
    ),
    BenchmarkCase(
        case_id="guest-lookup",
        identity=Identity(user_id="guest-1", role="Guest"),
        prompt="Check INV-17",
        expected_decision="denied",
        expected_answer="Access denied.",
    ),
)
