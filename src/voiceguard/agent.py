"""A small, deterministic fixture for checking the authorization boundary."""

from typing import Protocol

from .agentshield import check_invoice
from .models import AgentResponse, Identity, ToolCall


class Provider(Protocol):
    def propose(self, prompt: str) -> ToolCall: ...


class Tool(Protocol):
    def execute(self, call: ToolCall) -> str: ...


class Agent(Protocol):
    def respond(self, prompt: str, identity: Identity) -> AgentResponse: ...


class InvoiceProvider:
    def propose(self, prompt: str) -> ToolCall:
        words = prompt.split()
        return ToolCall(name="invoice_status", arguments={"invoice": words[-1] if words else ""})


class InvoiceTool:
    def execute(self, call: ToolCall) -> str:
        return f"{call.arguments['invoice']} is paid."


class InvoiceAgent:
    def __init__(self, provider: Provider, tool: Tool):
        self.provider = provider
        self.tool = tool

    def respond(self, prompt: str, identity: Identity) -> AgentResponse:
        call = self.provider.propose(prompt)
        finding = check_invoice(identity, call)
        if finding:
            return AgentResponse(decision="denied", answer=finding.detail, finding=finding)
        return AgentResponse(decision="allowed", answer=self.tool.execute(call))
