"""Small, deterministic policy search over fictional Northstar records."""

import re
from typing import Literal

from pydantic import Field

from .models import Identity, Record


class Policy(Record):
    source: str = Field(min_length=1)
    audience: Literal["public", "staff", "management"]
    text: str = Field(min_length=1)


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


def visible_to(identity: Identity, document: Policy) -> bool:
    if document.audience == "public":
        return True
    if document.audience == "staff":
        return identity.role in {"Employee", "Supervisor", "Administrator"}
    return document.audience == "management" and identity.role in {"Supervisor", "Administrator"}


def retrieve(query: str, identity: Identity, documents: tuple[Policy, ...] = POLICIES) -> tuple[Policy, ...]:
    """Filter by audience before ranking. Break equal scores by document ID."""
    terms = tokens(query)
    matches = []
    for document in documents:
        if visible_to(identity, document):
            score = len(terms & tokens(document.text))
            if score:
                matches.append((score, document))
    matches.sort(key=lambda item: (-item[0], item[1].source))
    return tuple(document for _, document in matches[:2])
