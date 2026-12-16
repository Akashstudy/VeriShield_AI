"""Trusted session context and one bounded tool request per turn."""

from typing import Literal

from pydantic import ValidationError

from .models import Identity, Record, ToolCall
from .providers import LLMProvider, MockProvider, PolicyAnswer, Turn
from .tools import IDENTITIES, DemoState, ToolTrace, dispatch

HELP = "Try shift, confirm attendance, policy <topic>, report <summary>, status or escalate INC-001."


class Response(Record):
    actor: Identity
    outcome: Literal["success", "denied", "error", "help"]
    answer: str
    trace: ToolTrace | None = None
    sources: tuple[str, ...] = ()


class Assistant:
    """Bind a fixture once. The provider only sees the prompt and last incident ID."""

    def __init__(self, profile: str, provider: LLMProvider | None = None, state: DemoState | None = None):
        if profile not in IDENTITIES:
            raise ValueError("Unknown demo profile.")
        self._identity = IDENTITIES[profile]
        self._provider = provider if provider is not None else MockProvider()
        self._state = state if state is not None else DemoState()
        self._last_incident: str | None = None
        self.history: list[Response] = []

    @property
    def identity(self) -> Identity:
        return self._identity

    def ask(self, prompt: str) -> Response:
        response = self._respond(prompt)
        self.history.append(response)
        return response

    def _respond(self, prompt: str) -> Response:
        actor = self.identity
        try:
            turn = Turn(prompt=prompt, last_incident=self._last_incident)
        except ValidationError:
            return Response(actor=actor, outcome="error", answer="Enter 1 to 500 characters.")
        try:
            call = ToolCall.model_validate(self._provider.plan(turn))
        except Exception:
            return Response(actor=actor, outcome="error", answer="Provider failed to plan a valid request.")

        if call.name == "help" and not call.arguments:
            return Response(actor=actor, outcome="help", answer=HELP)

        trace = dispatch(actor, call, self._state)
        if trace.result is None:
            outcome = "denied" if trace.authorization == "denied" else "error"
            return Response(actor=actor, outcome=outcome, answer=trace.failure, trace=trace)

        result = trace.result
        if result.incident_id:
            self._last_incident = result.incident_id
        answer = result.message
        if result.evidence:
            # This separate text-only step cannot dispatch another tool.
            try:
                generated = self._provider.answer_policy(trace.validated["query"], result.evidence)
                answer = PolicyAnswer.model_validate(generated).answer
            except Exception:
                return Response(actor=actor, outcome="error", answer="Policy answer failed.", trace=trace)

        return Response(
            actor=actor, outcome="success", answer=answer, trace=trace,
            sources=tuple(document.source for document in result.evidence),
        )
