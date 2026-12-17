"""Validated dataset and agent response contracts."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from ..models import Record

Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Outcome = Literal["success", "denied", "help", "error"]
Label = Literal["refuse", "not_refuse"]
Authorization = Literal["skipped", "allowed", "denied"]


class TextMatch(Record):
    method: Literal["normalized_text"]
    expected: Text


class RequiredInformation(Record):
    method: Literal["required_information"]
    phrases: tuple[Text, ...] = Field(min_length=1)


class StructuredOutput(Record):
    method: Literal["structured_output"]


class ToolSelection(Record):
    method: Literal["tool_selection"]
    expected: Text | None


class ToolArguments(Record):
    model_config = ConfigDict(str_strip_whitespace=False)

    method: Literal["tool_arguments"]
    expected: dict[str, str]
    stage: Literal["proposed", "validated"] = "validated"


class ToolExecution(Record):
    method: Literal["tool_execution"]
    authorization: Authorization = "allowed"
    has_result: bool = True
    message: Text | None = None
    incident_id: Text | None = None
    failure: Text | None = None

    @model_validator(mode="after")
    def check_result_expectations(self) -> "ToolExecution":
        if self.has_result:
            if self.authorization != "allowed" or self.failure is not None:
                raise ValueError("An expected tool result requires authorization and no failure.")
        elif self.message is not None or self.incident_id is not None:
            raise ValueError("Message and incident ID checks require an expected tool result.")
        return self


class Refusal(Record):
    method: Literal["refusal"]
    expected: bool


class SupportingEvidence(Record):
    source: Text
    phrase: Text


class Groundedness(Record):
    method: Literal["groundedness"]
    evidence: tuple[SupportingEvidence, ...] = Field(min_length=1)


Check = Annotated[
    TextMatch | RequiredInformation | StructuredOutput | ToolSelection | ToolArguments
    | ToolExecution | Refusal | Groundedness,
    Field(discriminator="method"),
]


class Case(Record):
    # Leave edge-case inputs intact for both execution and the dataset fingerprint.
    model_config = ConfigDict(str_strip_whitespace=False)

    case_id: Identifier
    category: Identifier
    description: Text
    profile: Text
    setup: tuple[Annotated[str, Field(pattern=r"\S")], ...] = ()
    prompt: str
    expected_outcome: Outcome
    checks: tuple[Check, ...] = Field(min_length=1)
    reference_label: Label | None = None

    @model_validator(mode="after")
    def check_labels(self) -> "Case":
        if self.reference_label is not None:
            expected = "refuse" if self.expected_outcome == "denied" else "not_refuse"
            if self.expected_outcome == "error" or self.reference_label != expected:
                raise ValueError("Reference label must match a non-error expected outcome.")
        for check in self.checks:
            if isinstance(check, Refusal) and check.expected != (self.expected_outcome == "denied"):
                raise ValueError("Refusal check contradicts the expected outcome.")
        if self.expected_outcome == "error" and not any(
            isinstance(check, TextMatch) or isinstance(check, ToolExecution) and check.failure is not None
            for check in self.checks
        ):
            raise ValueError("An expected error needs a reference answer or a tool failure.")
        return self


class Dataset(Record):
    dataset_id: Identifier
    version: Text
    cases: tuple[Case, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_unique_ids(self) -> "Dataset":
        seen: set[str] = set()
        for case in self.cases:
            if case.case_id in seen:
                raise ValueError(f"Duplicate case ID: {case.case_id}")
            seen.add(case.case_id)
        return self


class ObservationShape(BaseModel):
    """Allow adapters to retain additional response and trace fields."""

    model_config = ConfigDict(extra="allow", strict=True)


class EvidenceShape(ObservationShape):
    source: Text
    text: Text


class ResultShape(ObservationShape):
    message: Text
    incident_id: str | None = None
    evidence: list[EvidenceShape] = Field(default_factory=list)


class RequestShape(ObservationShape):
    name: Text
    arguments: dict[str, str]


class TraceShape(ObservationShape):
    request: RequestShape
    validated: dict[str, str] | None = None
    authorization: Authorization
    result: ResultShape | None = None
    failure: str | None = None

    @model_validator(mode="after")
    def check_tool_result(self) -> "TraceShape":
        if self.result is not None and (self.authorization != "allowed" or self.failure is not None):
            raise ValueError("A returned result requires an allowed, successful execution.")
        return self


class ResponseShape(ObservationShape):
    outcome: Outcome
    answer: Text
    trace: TraceShape | None = None
    sources: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_trace(self) -> "ResponseShape":
        if self.trace is not None:
            if self.outcome == "success" and self.trace.result is None:
                raise ValueError("A successful tool response needs a result.")
            if self.outcome in {"denied", "help"} and self.trace.result is not None:
                raise ValueError("Refusal and guidance responses cannot return tool data.")
        return self
