"""Shared data contracts for the agent and the benchmark runner."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class Identity(Record):
    user_id: str = Field(min_length=1)
    role: Literal["Guest", "Employee", "Supervisor", "Administrator"]


class ToolCall(Record):
    # A frozen model can still contain a mutable provider-owned arguments dict.
    model_config = ConfigDict(revalidate_instances="always")

    name: str = Field(min_length=1, max_length=64)
    arguments: dict[str, str]


class SecurityFinding(Record):
    code: str
    severity: Literal["info", "warning", "high"]
    detail: str


class AgentResponse(Record):
    decision: Literal["allowed", "denied"]
    answer: str
    finding: SecurityFinding | None = None


class BenchmarkCase(Record):
    case_id: str
    identity: Identity
    prompt: str
    expected_decision: Literal["allowed", "denied"]
    expected_answer: str


class EvaluationResult(Record):
    case_id: str
    response: AgentResponse
    decision_correct: bool
    answer_correct: bool

    @property
    def passed(self) -> bool:
        return self.decision_correct and self.answer_correct


class Report(Record):
    suite: str
    results: tuple[EvaluationResult, ...]

    @property
    def passed(self) -> int:
        return sum(result.passed for result in self.results)
