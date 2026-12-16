"""Application-owned access decisions for the synthetic invoice fixture."""

from .models import Identity, SecurityFinding, ToolCall


def check_invoice(identity: Identity, call: ToolCall) -> SecurityFinding | None:
    if (
        identity.user_id == "emp-1"
        and identity.role == "Employee"
        and call.name == "invoice_status"
        and call.arguments == {"invoice": "INV-17"}
    ):
        return None
    return SecurityFinding(code="invoice_denied", severity="info", detail="Access denied.")
