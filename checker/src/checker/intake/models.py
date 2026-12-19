"""Plain data types for Intake. No confidence scores and no "verified": only Verification may say that."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Person:
    name: str
    role: str


@dataclass(frozen=True)
class Declared:
    """What the applicant typed at the start of the case."""

    business_type: str
    business_name: str
    people: tuple[Person, ...]


@dataclass(frozen=True)
class Field:
    """One named value with where it came from. An empty field is stored explicitly (value None, method "none")."""

    key: str
    value: str | None
    page: int | None
    quote: str | None
    method: str  # "code" | "model-chose" | "model-quoted" | "none"
    span: tuple[int, int] | None = None  # character range of the quote on its page


@dataclass(frozen=True)
class Reading:
    """One file as Intake read it (latest file per slot). Hand-made until ticket 02."""

    document_type: str
    file_name: str
    person: str | None = None
    business_name: str | None = None
    named_people: tuple[str, ...] = ()
    # What the model said about the whole pack. Never read: completeness is decided by code alone.
    model_says_complete: bool = False
    fields: tuple[Field, ...] = ()
    file_hash: str = ""
    classified_by: str = "model"  # "model" | "label_only" (model unavailable, the slot label is trusted)

    def field(self, key: str) -> Field | None:
        return next((f for f in self.fields if f.key == key), None)


@dataclass(frozen=True)
class NotApplicable:
    """The applicant's declaration that they cannot supply a requirement, with a fixed reason code."""

    requirement_id: str
    reason: str


@dataclass(frozen=True)
class RequirementResult:
    id: str
    label: str
    tag: str  # "RBI" | "bank"
    status: str  # "met" | "missing" | "not_applicable"
    detail: str = ""


@dataclass(frozen=True)
class Flag:
    """An observation that never stops a case."""

    code: str
    subject: str
    documents: tuple[str, ...] = ()


@dataclass(frozen=True)
class RefusedDeclaration:
    requirement_id: str
    reason: str
    code: str  # "NA_NOT_ALLOWED" | "NOT_NEEDED" | "UNKNOWN_REQUIREMENT"


@dataclass(frozen=True)
class ConflictValue:
    document_type: str
    value: str


@dataclass(frozen=True)
class Conflict:
    """Two documents disagree on a field. Both values are kept; judging them is Verification's job."""

    field: str
    values: tuple[ConflictValue, ...]


@dataclass(frozen=True)
class ApplicationRecord:
    requirements: tuple[RequirementResult, ...]
    complete: bool
    flags: tuple[Flag, ...] = ()
    conflicts: tuple[Conflict, ...] = ()
    refused_declarations: tuple[RefusedDeclaration, ...] = ()
