"""Adapter shared by the Northstar evaluation CLI and dashboard."""

from pydantic import JsonValue

from ..assistant import Assistant
from ..providers import MAX_COMPLETION_TOKENS, MAX_RETRIES, HostedProvider, LLMProvider, MockProvider
from .results import ProviderInfo, RunReport
from .runner import run
from .schema import Dataset

MOCK_INFO = ProviderInfo(
    identifier="northstar-mock", mode="mock",
    configuration={"command_grammar": "stage-2", "session_isolation": "case"},
)


class NorthstarSession:
    def __init__(self, profile: str, provider: LLMProvider | None):
        self.assistant = Assistant(profile, provider)

    def ask(self, prompt: str) -> dict[str, JsonValue]:
        return self.assistant.ask(prompt).model_dump(mode="json")


def evaluate_northstar(
    dataset: Dataset, *, provider: LLMProvider | None = None, info: ProviderInfo | None = None,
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
    return run(dataset, lambda profile: NorthstarSession(profile, provider), actual)
