"""Approved rules: person-approved rewrites of harmless name or address differences, applied only by code.

A rule can only help a comparison that is `needs_review` reach `verified`. It never touches `mismatch`, `expired`,
`invalid`, `source_unavailable`, or any identifier check, because only name and address comparisons call into this module.
"""

import re
from dataclasses import dataclass
from typing import Any

from .matching import numbers_clash, normalise, similarity, status_for

RULE_TYPES = ("abbreviation", "spacing", "word_order", "spelling_variant")  # the closed list
FIELD_KINDS = ("name", "address", "either")


@dataclass(frozen=True)
class Rule:
    id: str  # "R-1"
    type: str
    find: str
    replace: str
    field_kind: str  # "name" | "address" | "either"
    business_type: str | None
    approver: str  # who approved it, shown with the result ("Priya" or "Priya and Dev")
    status: str = "approved"  # "pending" | "approved" | "off" | "rejected"
    reason: str = ""  # why it was rejected
    cases: int = 0  # different cases that showed the difference (suggestions only)
    source_analysts: frozenset[str] = frozenset()  # analysts whose cases produced the suggestion, kept for the record
    approver_ids: tuple[str, ...] = ()  # who approved
    approver_names: tuple[str, ...] = ()  # their display names, in order; `approver` is these joined for display

    @property
    def text(self) -> str:
        return f"{self.find} = {self.replace}"


@dataclass(frozen=True)
class RuleSet:
    version: int = 0
    rules: tuple[Rule, ...] = ()

    def active(self, measure: str, business_type: str) -> tuple[Rule, ...]:
        return tuple(
            r for r in self.rules
            if r.status == "approved" and r.field_kind in (measure, "either") and r.business_type in (None, business_type)
        )


@dataclass(frozen=True)
class AppliedRule:
    id: str
    text: str
    approver: str


@dataclass(frozen=True)
class Comparison:
    score: float
    status: str
    why: str | None  # set when a rule changed or blocked the outcome
    applied: tuple[AppliedRule, ...] = ()


def risk_of(rule: Rule) -> str:
    """Risk is set by code from type and scope, never by a person or the model. Wider scope is riskier."""
    wide = (rule.field_kind == "either") + (rule.business_type is None)
    base = 1 if rule.type == "word_order" else 0
    return ("low", "medium", "high")[min(2, wide + base)]


def _phrase(rule: Rule) -> tuple[str, str]:
    return normalise(rule.find), normalise(rule.replace)


def _rewrite(text: str, rules: tuple[Rule, ...]) -> tuple[str, list[Rule]]:
    original = f" {normalise(text)} "
    fired = [r for r in rules if _phrase(r)[0] and re.search(rf" {re.escape(_phrase(r)[0])} ", original)]  # judged on the original text
    out = original
    for rule in fired:
        find, replace = _phrase(rule)
        out = re.sub(rf"(?<= ){re.escape(find)}(?= )", replace, out)
    return out.strip(), fired


def _disagree(fired: list[Rule]) -> tuple[Rule, Rule] | None:
    for i, a in enumerate(fired):
        for b in fired[i + 1 :]:
            if _phrase(a)[0] == _phrase(b)[0] and _phrase(a)[1] != _phrase(b)[1]:
                return a, b
    return None


def conflict_between(a: Rule, b: Rule) -> bool:
    """Same find with a different replacement, or one rule undoing the other, in overlapping scope."""
    if not (a.field_kind == b.field_kind or "either" in (a.field_kind, b.field_kind)):
        return False
    if a.business_type and b.business_type and a.business_type != b.business_type:
        return False
    (af, ar), (bf, br) = _phrase(a), _phrase(b)
    return (af == bf and ar != br) or (af == br and ar == bf)


def compare(values: list[str], measure: str, bands: tuple[float, float], business_type: str, rules: RuleSet) -> Comparison:
    """Similarity of the lowest pair, and the status. Rules apply only to a `needs_review` and only ever give `verified`."""
    low = min(similarity(a, b) for i, a in enumerate(values) for b in values[i + 1 :])
    status = status_for(low, *bands)
    if measure == "address" and any(numbers_clash(a, b) for i, a in enumerate(values) for b in values[i + 1 :]):
        return Comparison(low, "mismatch", "The shop, plot or PIN code numbers differ.")
    if status != "needs_review":
        return Comparison(low, status, None)
    active = rules.active(measure, business_type)
    rewritten, fired = [], []
    for v in values:
        text, used = _rewrite(v, active)
        rewritten.append(text)
        fired += [r for r in used if r not in fired]
    if not fired:
        return Comparison(low, status, None)
    clash = _disagree(fired)
    if clash:
        return Comparison(low, status, f"Rules {clash[0].id} and {clash[1].id} disagree on this text, so it stays for a person to look at.")
    after = min(similarity(a, b) for i, a in enumerate(rewritten) for b in rewritten[i + 1 :])
    if status_for(after, *bands) != "verified":
        return Comparison(low, status, None)
    applied = tuple(AppliedRule(r.id, r.text, r.approver) for r in fired)
    return Comparison(after, "verified", "Verified under " + ", ".join(a.id for a in applied) + ".", applied)


def as_dict(rule: Rule) -> dict[str, Any]:
    return {f: getattr(rule, f) for f in ("id", "type", "find", "replace", "field_kind", "business_type", "approver", "status")}
