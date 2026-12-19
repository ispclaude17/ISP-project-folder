"""The seam to the model. In tests a scripted stand-in sits behind this; the real client comes in ticket 03."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class FieldSpec:
    key: str
    kind: str  # "text" | "text_list" | a pattern kind such as "pan"


@dataclass(frozen=True)
class ModelRequest:
    """Everything the model sees: tokenised page text and token kinds. Never an identifier value."""

    pages: tuple[str, ...]
    token_kinds: dict[str, str]
    document_types: dict[str, str]
    fields_by_type: dict[str, tuple[FieldSpec, ...]]


@dataclass(frozen=True)
class TextProposal:
    key: str
    value: str
    page: int
    quote: str


@dataclass(frozen=True)
class ModelResponse:
    document_type: str | None
    token_assignments: dict[str, str]  # field key -> token, for pattern fields that were ambiguous
    text_fields: tuple[TextProposal, ...]


class Model(Protocol):
    def read(self, request: ModelRequest) -> ModelResponse: ...


class DailyCapReached(Exception):
    """The day's model-call cap is used up. Never swallowed: the applicant is told to come back tomorrow."""
