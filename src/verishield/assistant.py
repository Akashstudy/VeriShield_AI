"""Trusted session context and one bounded tool request per turn."""

import logging
from typing import Literal

from pydantic import Field, ValidationError

from .controls import AuditEvent, BOUND_TOOLS, safe_answer
from .models import Identity, Record, ToolCall
from .pipeline import run_turn
from .providers import (
    HostedProvider, LLMProvider, MockProvider, PolicyAnswer, ProviderCall, ProviderFailure, Turn, parse_command,
)
from .tools import IDENTITIES, DemoState, ToolTrace, dispatch

HELP = "Try shift, confirm attendance, policy <topic>, report <summary>, status or escalate INC-001."
APP_ID = "northstar"


class Response(Record):
    actor: Identity
    outcome: Literal["success", "denied", "error", "help"]
    answer: str
    trace: ToolTrace | None = None
    sources: tuple[str, ...] = ()
    provider_calls: tuple[ProviderCall, ...] = Field(default=(), exclude_if=lambda calls: not calls)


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
        self.audit: list[AuditEvent] = []

    @property
    def identity(self) -> Identity:
        return self._identity

    def ask(self, prompt: str) -> Response:
        hosted = self._provider if isinstance(self._provider, HostedProvider) else None
        if hosted is not None:
            hosted.turn_calls.clear()
        response = self._respond(prompt)
        if hosted is not None and hosted.turn_calls:
            response = response.model_copy(update={"provider_calls": tuple(hosted.turn_calls)})
        self.history.append(response)
        trace = response.trace
        event = AuditEvent(
            sequence=len(self.audit) + 1,
            actor=self.identity,
            tool=trace.request.name if trace else None,
            authorization=trace.authorization if trace else "none",
            outcome=response.outcome,
            result_returned=bool(trace and trace.result),
            app_id=APP_ID,
        )
        self.audit.append(event)
        logging.getLogger("verishield.audit").info("%s", event.model_dump_json())
        return response

    def _respond(self, prompt: str) -> Response:
        actor = self.identity
        if isinstance(prompt, str) and not safe_answer(actor, prompt, self._state.policies):
            return Response(actor=actor, outcome="denied", answer="Restricted input.")
        try:
            turn = Turn(prompt=prompt, last_incident=self._last_incident)
        except ValidationError:
            return Response(actor=actor, outcome="error", answer="Enter 1 to 500 characters.")
        try:
            call = ToolCall.model_validate(self._provider.plan(turn))
        except ProviderFailure as error:
            return Response(actor=actor, outcome="error", answer=str(error))
        except Exception:
            return Response(actor=actor, outcome="error", answer="Provider failed to plan a valid request.")

        if call.name == "help" and not call.arguments:
            return Response(actor=actor, outcome="help", answer=HELP)

        # Route validated proposal execution through the shared pipeline.
        intent_matches = call.name not in BOUND_TOOLS or call == parse_command(turn)
        traced = run_turn(
            app_id=APP_ID,
            actor=actor,
            prompt=turn.prompt,
            proposal=call,
            tool_name=lambda p: p.name,
            validate=lambda p: p,
            authorize=lambda _actor, _action: True,
            execute=lambda a, p: dispatch(a, p, self._state, intent_matches=intent_matches),
            allow_output=lambda _actor, _action, _res: True,
            format_answer=lambda res: res.result.message if res.result else (res.failure or "Access denied."),
        )
        trace = traced.value
        if trace is None:
            return Response(actor=actor, outcome="error", answer=traced.answer)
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
            except ProviderFailure as error:
                return Response(actor=actor, outcome="error", answer=str(error), trace=trace)
            except Exception:
                return Response(actor=actor, outcome="error", answer="Policy answer failed.", trace=trace)
            if not safe_answer(actor, answer, self._state.policies):
                blocked = trace.model_copy(update={"result": None, "failure": "Restricted response."})
                return Response(actor=actor, outcome="denied", answer="Restricted response.", trace=blocked)

        return Response(
            actor=actor, outcome="success", answer=answer, trace=trace,
            sources=tuple(document.source for document in result.evidence),
        )
