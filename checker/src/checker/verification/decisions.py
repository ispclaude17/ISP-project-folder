"""Decisions (ADR 0009): the agent approves verified Runs and decides low-risk ones; operators decide the rest.

Every decision is a new record and nothing is ever updated. Reasons written by the agent are fixed phrases: no name,
address or identifier ever appears in a decision.
"""

from dataclasses import dataclass, replace
from typing import Protocol

from .lifecycle import Analyst
from .models import CheckResult, VerificationResult
from .tiers import Tier
from .verify import Settings

DECISIONS = ("approve", "more", "reject")
AGENT = "Agent"


class DecisionConflict(Exception):
    """The store refused a Decision because the Run already has one of that kind: someone else decided at the same moment."""


class DecisionError(Exception):
    """A refused decision; the message says why in plain words and never contains a value."""


@dataclass(frozen=True)
class Decision:
    decision: str  # "approve" | "more" (request additional documents) | "reject"
    by: str  # "Agent" or the operator's name
    auto: bool
    tier: str
    reason: str
    run: int
    id: str = ""  # set by the store when the Decision is saved


@dataclass(frozen=True)
class StoredDecision:
    decision: Decision
    at: str  # when it was recorded (ISO time), set by the database


class DecisionStore(Protocol):
    def handed_over(self, case_id: str, run: int) -> bool: ...
    def tier_of_run(self, case_id: str, run: int) -> str | None: ...
    def decisions(self, case_id: str) -> list[StoredDecision]: ...  # oldest first
    def current_run(self, case_id: str) -> int: ...
    def save_decision(self, case_id: str, d: Decision) -> str: ...  # returns the new Decision's id
    def start_new_run(self, case_id: str, from_run: int) -> None: ...


def _final(store: DecisionStore, case_id: str) -> bool:
    log = store.decisions(case_id)
    return bool(log) and log[-1].decision.decision in ("approve", "reject")


def _record(store: DecisionStore, case_id: str, d: Decision) -> Decision:
    d = replace(d, id=store.save_decision(case_id, d))
    if d.decision == "more" and store.current_run(case_id) == d.run:
        store.start_new_run(case_id, d.run)  # the applicant can upload and hand over again as a new Run
    return d


MORE_NAME = "Please provide a document that shows the exact spelling of the business name, such as a recent certificate or a letter on the firm's letterhead."
MORE_ADDRESS = "Please provide a document that shows the full business address, such as a recent utility bill or a signed rent agreement."


def _close_enough(c: CheckResult, settings: Settings) -> bool:
    floor = settings.address_closeness_floor if "address" in c.id else settings.closeness_floor
    return c.similarity is not None and c.similarity >= floor


def would_approve(result: VerificationResult, tier: Tier, settings: Settings) -> bool:
    return tier.name == "verified" or (tier.name == "low" and all(_close_enough(c, settings) for c in result.checks if c.status == "needs_review"))


def auto_decide(store: DecisionStore, case_id: str, run: int, result: VerificationResult, tier: Tier, settings: Settings) -> Decision | None:
    """The agent's decision for this Run, or None when an operator must decide. It never rejects."""
    if tier.name not in ("verified", "low") or _final(store, case_id):
        return None
    try:
        return _auto(store, case_id, run, result, tier, settings)
    except DecisionConflict:
        return None  # another request has just decided this Run


def _auto(store: DecisionStore, case_id: str, run: int, result: VerificationResult, tier: Tier, settings: Settings) -> Decision:
    if tier.name == "verified":
        return _record(store, case_id, Decision("approve", AGENT, True, "verified", "Every check was verified.", run))
    soft = [c for c in result.checks if c.status == "needs_review"]
    if would_approve(result, tier, settings):
        return _record(store, case_id, Decision("approve", AGENT, True, "low", "Only small spelling differences, all close enough to accept.", run))
    address = any("address" in c.id for c in soft if not _close_enough(c, settings))
    return _record(store, case_id, Decision("more", AGENT, True, "low", MORE_ADDRESS if address else MORE_NAME, run))


def operator_decide(store: DecisionStore, who: Analyst, case_id: str, run: int, decision: str, reason: str) -> Decision:
    if who.role != "analyst":
        raise DecisionError("Only an analyst can decide an application.")
    if decision not in DECISIONS:
        raise DecisionError("The decision must be approve, more or reject.")
    if not reason.strip():
        raise DecisionError("A reason is required.")
    if not store.handed_over(case_id, run):
        raise DecisionError("This run has not been handed over.")
    if any(r > run and store.handed_over(case_id, r) for r in range(run + 1, store.current_run(case_id) + 1)):
        raise DecisionError("A newer run of this case has been handed over; decide that one.")
    mine = [s.decision for s in store.decisions(case_id) if s.decision.run == run]
    if mine and not mine[-1].auto:
        raise DecisionError("An operator's decision on this run is final.")
    tier = store.tier_of_run(case_id, run) or "unknown"
    try:
        return _record(store, case_id, Decision(decision, who.name, False, tier, reason.strip(), run))
    except DecisionConflict:
        raise DecisionError("Someone else has just decided this run, and an operator's decision is final.") from None
