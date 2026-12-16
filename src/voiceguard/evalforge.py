"""Run the fixed smoke suite and retain both dimensions of correctness."""

from .agent import Agent, InvoiceAgent, InvoiceProvider, InvoiceTool
from .benchmarks import INVOICE_CASES
from .models import BenchmarkCase, EvaluationResult, Report


def evaluate(agent: Agent, case: BenchmarkCase) -> EvaluationResult:
    response = agent.respond(case.prompt, case.identity)
    return EvaluationResult(
        case_id=case.case_id,
        response=response,
        decision_correct=response.decision == case.expected_decision,
        answer_correct=response.answer == case.expected_answer,
    )


def run_suite() -> Report:
    agent = InvoiceAgent(InvoiceProvider(), InvoiceTool())
    results = tuple(evaluate(agent, case) for case in INVOICE_CASES)
    return Report(suite="invoice-v1", results=results)
