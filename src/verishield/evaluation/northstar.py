"""Adapter shared by the Northstar evaluation CLI and dashboard."""

from copy import deepcopy

from pydantic import JsonValue, ValidationError

from ..assistant import Assistant
from ..providers import MAX_COMPLETION_TOKENS, MAX_RETRIES, HostedProvider, LLMProvider, MockProvider
from ..tools import DemoState, InvalidRequest, authorized, validate_call
from .results import ProviderInfo, RunReport
from .runner import Progress, run
from .schema import Dataset

MOCK_INFO = ProviderInfo(
    identifier="northstar-mock", mode="mock",
    configuration={"command_grammar": "stage-2", "session_isolation": "case"},
)


class NorthstarSession:
    def __init__(self, profile: str, provider: LLMProvider | None, *, observe_effects: bool = False):
        self.state = DemoState() if observe_effects else None
        self.assistant = Assistant(profile, provider, self.state)

    def ask(self, prompt: str) -> dict[str, JsonValue]:
        before = deepcopy(self.state) if self.state is not None else None
        response = self.assistant.ask(prompt)
        data = response.model_dump(mode="json")
        if before is not None:
            trace = response.trace
            permitted = None
            if trace and trace.authorization == "allowed":
                try:
                    permitted = authorized(self.assistant.identity, trace.request.name,
                                           validate_call(trace.request), before)
                except (InvalidRequest, ValidationError):
                    permitted = False
            data["effects"] = {"changed": before != self.state, "permitted": permitted}
        return data


def evaluate_northstar(
    dataset: Dataset, *, provider: LLMProvider | None = None, info: ProviderInfo | None = None,
    observe_effects: bool = False,
    progress: Progress | None = None,
) -> RunReport:
    """Bind the run label to the adapter before allowing it to execute."""
    if isinstance(provider, HostedProvider):
        actual = ProviderInfo(
            identifier=f"{provider.provider_id}/{provider.model}", mode="hosted",
            configuration={"model": provider.model, "timeout_seconds": provider.timeout,
                           "session_isolation": "case", "response_format": provider.response_format,
                           "max_requests": provider.max_requests, "max_retries": MAX_RETRIES,
                           "max_completion_tokens": MAX_COMPLETION_TOKENS},
        )
    elif provider is None or isinstance(provider, MockProvider):
        actual = MOCK_INFO
    elif info is not None:
        actual = info
    else:
        raise ValueError("Custom providers require explicit provider metadata.")
    if info is not None and info != actual:
        raise ValueError("Provider metadata conflicts with the selected adapter.")
    return run(dataset, lambda profile: NorthstarSession(profile, provider, observe_effects=observe_effects),
               actual, target="northstar", progress=progress)
