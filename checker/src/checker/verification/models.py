"""Plain data types for Verification. Only code sets a status; "verified" is only ever set here, by code."""

from dataclasses import dataclass, field
from datetime import date

STATUSES = ("verified", "mismatch", "invalid", "expired", "needs_review", "source_unavailable", "not_checked")


@dataclass(frozen=True)
class Citation:
    """Where a value came from: a document page or a registry record. Never a score."""

    kind: str  # "document" | "registry"
    source: str  # document type (with person for person documents) or registry name
    page: int | None = None  # documents
    record_id: str | None = None  # registry
    quote: str | None = None


@dataclass(frozen=True)
class CheckResult:
    id: str
    group: str
    label: str
    tag: str  # "RBI" | "bank"
    status: str
    why: str
    values: dict[str, str] = field(default_factory=dict)  # column key -> value shown to the operator
    similarity: float | None = None
    citations: tuple[Citation, ...] = ()
    partly_confirmed: str | None = None


@dataclass(frozen=True)
class VerificationResult:
    as_of: date
    checks: tuple[CheckResult, ...]
