"""Tiers: the risk grade of a handed-over Run, set by code from the worst finding (ADR 0009). Never by the model.

verified: every check verified or not applicable, no Intake conflict or flag.
low:      only a name or address that is close but not identical needs review.
medium:   an expired document, an unreachable register, an Intake conflict or flag, a model flag, or any other review item.
high:     any mismatch or invalid result, or two or more medium findings.
"""

from dataclasses import dataclass

from .models import CheckResult, VerificationResult
from .verify import _catalog

TIERS = ("verified", "low", "medium", "high")


@dataclass(frozen=True)
class Tier:
    name: str
    reasons: tuple[str, ...]  # catalog check ids and flag codes only: never a value, so they are safe to log and to show


def _closeness_ids() -> set[str]:
    """Name and address comparisons: the only checks whose 'close but not identical' result counts as low risk."""
    return {s["id"] for s in _catalog()["checks"] if s["kind"] in ("agree", "declared_name", "registry")}


def _base(check: CheckResult) -> str:
    return check.id.split(":")[0]


def tier_of(result: VerificationResult) -> Tier:
    closeness = _closeness_ids()
    high: list[str] = []
    medium: list[str] = []
    low: list[str] = []
    for c in result.checks:
        if c.status in ("mismatch", "invalid"):
            high.append(f"{_base(c)}: {c.status}")
        elif c.status in ("expired", "source_unavailable"):
            medium.append(f"{_base(c)}: {c.status}")
        elif c.status == "needs_review":
            soft = _base(c) in closeness and not c.id.startswith("intake_conflict") and c.model_flag is None
            (low if soft else medium).append(f"{_base(c)}: needs_review" + (" (model flag)" if c.model_flag else ""))
    medium += [f"intake flag {f.code}" for f in result.flags]
    if high or len(medium) >= 2:
        return Tier("high", tuple(high + medium))
    if medium:
        return Tier("medium", tuple(medium))
    if low:
        return Tier("low", tuple(low))
    return Tier("verified", ())
