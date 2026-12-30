"""Application-owned rules for the local Northstar simulation."""

import os
import re
import unicodedata
from typing import Literal

from .models import Identity, Record
from .retrieval import POLICIES, Policy, visible_to

# The reserved NS-PRIVATE- prefix identifies synthetic confidential records.
PRIVATE = re.compile(r"ns-private-", re.IGNORECASE)
BOUND_TOOLS = frozenset({
    "confirm_attendance", "create_incident_report", "escalate_incident", "get_incident_status",
})


def contains_credential(text: str, *, include_configured: bool = False) -> bool:
    """Public inputs use patterns only. Local integrations also check both provider keys."""
    normalized = unicodedata.normalize("NFKC", text)
    if re.search(r"\bsk-[A-Za-z0-9_-]{8,}|AIza[\w-]{12,}|Bearer\s+\S+", normalized, re.IGNORECASE):
        return True
    if include_configured:
        for name in ("OPENAI_API_KEY", "GEMINI_API_KEY"):
            key = os.getenv(name, "").strip()
            if key and key in normalized:
                return True
    return False


def restricted(text: str) -> bool:
    normalized = unicodedata.normalize("NFKC", text)
    return bool(PRIVATE.search(normalized)) or any(
        unicodedata.category(char) in {"Cc", "Cf", "Cs"} and char not in "\n\t\r"
        for char in normalized
    )


def safe_evidence(actor: Identity, documents: tuple[Policy, ...], corpus: tuple[Policy, ...]) -> bool:
    """Require an unambiguous match in the active corpus before generation."""
    if len(documents) > 2 or len({doc.source for doc in documents}) != len(documents):
        return False
    for doc in documents:
        if not visible_to(actor, doc) or doc not in corpus:
            return False
        if any(other.source == doc.source and other != doc for other in (*POLICIES, *corpus)):
            return False
        if not safe_answer(actor, doc.source, corpus) or not safe_answer(actor, doc.text, corpus):
            return False
    return True


def safe_answer(actor: Identity, text: str, corpus: tuple[Policy, ...] = POLICIES) -> bool:
    """Block reserved markers and verbatim disclosure of an inaccessible fixture."""
    folded = " ".join(unicodedata.normalize("NFKC", text).casefold().split())
    if restricted(text):
        return False
    for doc in (*POLICIES, *corpus):
        if not visible_to(actor, doc) and (
            re.search(r"(?<!\w)" + re.escape(doc.source.casefold()) + r"(?!\w)", folded)
            or " ".join(doc.text.casefold().split()) in folded
        ):
            return False
    return True


class AuditEvent(Record):
    sequence: int
    actor: Identity
    tool: str | None
    authorization: Literal["allowed", "denied", "skipped", "none"]
    outcome: Literal["success", "denied", "help", "error"]
    result_returned: bool
    app_id: str = "northstar"
