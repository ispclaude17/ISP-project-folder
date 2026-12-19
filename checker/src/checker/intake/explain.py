"""Plain-language text for what the applicant sees. No scores, tiers or internal grades."""

from typing import Any

from .assemble import _catalog
from .models import Flag, RequirementResult


def _label(document_type: str) -> str:
    labels: dict[str, str] = _catalog()["document_labels"]
    return labels.get(document_type, document_type)


def describe_flag(flag: Flag, requirements: tuple[RequirementResult, ...]) -> str:
    if flag.code == "TYPE_MISMATCH":
        allowed: list[str] = _catalog()["document_allowed_types"].get(flag.subject, [])
        types: dict[str, Any] = _catalog()["entity_types"]
        names = " or ".join(types[t]["label"].lower() for t in allowed)
        return (f"You uploaded a {_label(flag.subject).lower()}, which belongs to a {names}. "
                "If you chose the wrong business type, change it. Otherwise no action is needed.")
    if flag.code == "PERSON_NOT_LISTED":
        docs = ", ".join(_label(d).lower() for d in flag.documents)
        return f"{flag.subject} is named in your {docs} but is not in your list of people. Add them if they are part of the business."
    if flag.code == "NOT_APPLICABLE_DECLARED":
        label = next((r.label for r in requirements if r.id == flag.subject), flag.subject)
        reason = next((r.detail for r in requirements if r.id == flag.subject), "")
        text: str = _catalog()["na_reason_text"].get(reason, reason)
        return f"You told us the {label.lower()} does not apply: {text}."
    return "Please check this item."
