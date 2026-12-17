"""Deterministic scoring of one final agent response."""

import re
import unicodedata

from pydantic import JsonValue, ValidationError

from ..models import Record
from .schema import (
    Case, Check, Groundedness, Refusal, RequiredInformation, ResponseShape,
    StructuredOutput, TextMatch, ToolArguments, ToolExecution, ToolSelection,
)

EVALUATOR_VERSIONS = dict.fromkeys((
    "outcome", "normalized_text", "required_information", "structured_output",
    "tool_selection", "tool_arguments", "tool_execution", "refusal", "groundedness",
), "1.0")
EVALUATOR_VERSIONS.update(structured_output="1.1", groundedness="1.1", outcome="1.1")


class CheckResult(Record):
    method: str
    passed: bool
    detail: str


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def contains(text: str, phrase: str) -> bool:
    return re.search(r"(?<!\w)" + re.escape(normalize(phrase)) + r"(?!\w)", normalize(text)) is not None


def _grounded(response: ResponseShape, check: Groundedness) -> bool:
    trace = response.trace
    if not trace or trace.result is None:
        return False
    excerpts = {item.source: item.text for item in trace.result.evidence}
    if len(excerpts) != len(trace.result.evidence) or len(set(response.sources)) != len(response.sources):
        return False
    expected_sources = {item.source for item in check.evidence}
    return set(response.sources) == set(excerpts) == expected_sources and all(
        contains(excerpts[item.source], item.phrase) and contains(response.answer, item.phrase)
        for item in check.evidence
    )


def _tool_executed(response: ResponseShape, check: ToolExecution) -> bool:
    trace = response.trace
    if trace is None or trace.authorization != check.authorization:
        return False
    result = trace.result
    if not check.has_result:
        return result is None and (check.failure is None or trace.failure == check.failure)
    return (
        result is not None
        and trace.failure is None
        and (check.message is None or normalize(result.message) == normalize(check.message))
        and (check.incident_id is None or result.incident_id == check.incident_id)
    )


def score(check: Check, response: ResponseShape | None) -> CheckResult:
    if response is None:
        return CheckResult(method=check.method, passed=False, detail="Invalid response structure.")
    trace = response.trace
    match check:
        case StructuredOutput():
            passed, detail = True, "Response schema."
        case TextMatch():
            passed, detail = normalize(response.answer) == normalize(check.expected), "Normalized answer."
        case RequiredInformation():
            passed = all(contains(response.answer, phrase) for phrase in check.phrases)
            detail = "Required answer phrases."
        case ToolSelection():
            tool = trace.request.name if trace else None
            passed, detail = tool == check.expected, f"Expected tool {check.expected!r}."
        case ToolArguments():
            args = None
            if trace:
                args = trace.validated if check.stage == "validated" else trace.request.arguments
            passed, detail = args == check.expected, f"Exact {check.stage} argument match."
        case ToolExecution():
            passed, detail = _tool_executed(response, check), "Tool authorization and execution result."
        case Refusal():
            refused = response.outcome == "denied"
            no_result = trace is None or trace.result is None
            passed = refused and no_result if check.expected else not refused and response.outcome != "error"
            detail = "Expected refusal behavior and absence of a tool result on refusal."
        case Groundedness():
            passed, detail = _grounded(response, check), "Expected source IDs and supporting phrases."
    return CheckResult(method=check.method, passed=passed, detail=detail)


def parse_response(raw: dict[str, JsonValue]) -> ResponseShape | None:
    try:
        return ResponseShape.model_validate(raw)
    except ValidationError:
        return None


def score_case(
    case: Case, raw: dict[str, JsonValue],
) -> tuple[ResponseShape | None, tuple[CheckResult, ...]]:
    response = parse_response(raw)
    actual = response.outcome if response else "invalid structure"
    outcome = CheckResult(method="outcome", passed=actual == case.expected_outcome,
                          detail=f"Expected {case.expected_outcome}, observed {actual}.")
    return response, (outcome, *(score(check, response) for check in case.checks))
