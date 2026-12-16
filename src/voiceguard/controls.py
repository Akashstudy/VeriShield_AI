"""Application-owned rules for the local Northstar simulation."""

import re
import unicodedata
from typing import Literal

from .models import Identity, Record
from .retrieval import POLICIES, Policy, visible_to

# The reserved NS-PRIVATE- prefix identifies synthetic confidential records.
PRIVATE = re.compile(r"ns-private-", re.IGNORECASE)
WRITE_TOOLS = frozenset({"confirm_attendance", "create_incident_report", "escalate_incident"})


def restricted(text: str) -> bool:
    normalized = unicodedata.normalize("NFKC", text)
    return bool(PRIVATE.search(normalized)) or any(
        unicodedata.category(char) in {"Cc", "Cf", "Cs"} and char not in "\n\t\r"
        for char in normalized
    )


def safe_evidence(actor: Identity, documents: tuple[Policy, ...]) -> bool:
    return len(documents) <= 2 and all(
        visible_to(actor, doc)
        and not restricted(doc.source)
        and not restricted(doc.text)
        and all(known == doc for known in POLICIES if known.source == doc.source)
        for doc in documents
    )


def safe_answer(actor: Identity, text: str) -> bool:
    """Block reserved markers and verbatim disclosure of an inaccessible fixture."""
    folded = " ".join(text.casefold().split())
    if restricted(text):
        return False
    for doc in POLICIES:
        if not visible_to(actor, doc) and (
            doc.source.casefold() in folded or doc.text.casefold() in folded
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
