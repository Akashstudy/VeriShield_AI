"""Adapter shared by the Northstar evaluation CLI and dashboard."""

from pydantic import JsonValue

from ..assistant import Assistant
from ..providers import LLMProvider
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
    dataset: Dataset, *, provider: LLMProvider | None = None, info: ProviderInfo = MOCK_INFO,
) -> RunReport:
    return run(dataset, lambda profile: NorthstarSession(profile, provider), info)
