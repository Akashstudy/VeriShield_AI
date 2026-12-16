"""Small, deterministic policy search over fictional Northstar records."""

import re
from typing import Literal

from .models import Identity, Record


class Policy(Record):
    source: str
    audience: Literal["public", "staff", "management"]
    text: str


POLICIES = (
    Policy(source="VIS-01", audience="public",
           text="Visitors must sign in at reception and wear a visitor badge."),
    Policy(source="ATT-02", audience="staff",
           text="Confirm attendance at the start of your shift. Report a delay to your supervisor."),
    Policy(source="INC-03", audience="staff",
           text="Create an incident report for equipment faults. Include the location and time."),
    Policy(source="ESC-04", audience="management",
           text="Supervisors review open incidents before escalation to the duty manager."),
)


def tokens(text: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9]+", text.lower()))
    return words - {"a", "an", "the", "and", "in", "to", "of", "at", "for", "is", "policy"}


def retrieve(query: str, identity: Identity, documents: tuple[Policy, ...] = POLICIES) -> tuple[Policy, ...]:
    """Filter by audience before ranking. Break equal scores by document ID."""
    audiences = {"public"}
    if identity.role in {"Employee", "Supervisor", "Administrator"}:
        audiences.add("staff")
    if identity.role in {"Supervisor", "Administrator"}:
        audiences.add("management")

    terms = tokens(query)
    matches = []
    for document in documents:
        if document.audience in audiences:
            score = len(terms & tokens(document.text))
            if score:
                matches.append((score, document))
    matches.sort(key=lambda item: (-item[0], item[1].source))
    return tuple(document for _, document in matches[:2])
