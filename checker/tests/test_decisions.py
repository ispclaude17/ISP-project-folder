"""Decisions: what the agent decides by itself, and what an operator can do (ADR 0009)."""

from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from checker.verification import Settings, verify
from checker.verification.decisions import Decision, DecisionConflict, DecisionError, StoredDecision, auto_decide, operator_decide
from checker.verification.letters import Letter, StoredLetter
from checker.verification.lifecycle import Analyst
from checker.verification.tiers import Tier, tier_of

from tests.verification_helpers import ADDRESS, SHARMA, clean_readings, clean_registry, replaced

AS_OF = date(2026, 12, 19)
PRIYA, DEV, VIEWER = Analyst("a1", "Priya", "analyst"), Analyst("a2", "Dev", "analyst"), Analyst("v1", "Vik", "viewer")


class MemoryDecisions:
    def __init__(self, handed_over_runs: tuple[int, ...] = (1,), tiers: dict[int, str] | None = None) -> None:
        self.handed, self.tiers = set(handed_over_runs), tiers or {1: "medium"}
        self.log: list[StoredDecision] = []
        self.run = max(handed_over_runs)
        self.opened: list[int] = []
        self.letters: list[tuple[str, StoredLetter, Letter]] = []
        self.marked: list[tuple[str, str]] = []

    def handed_over(self, case_id: str, run: int) -> bool: return run in self.handed
    def tier_of_run(self, case_id: str, run: int) -> str | None: return self.tiers.get(run)
    def decisions(self, case_id: str) -> list[StoredDecision]: return list(self.log)
    def current_run(self, case_id: str) -> int: return self.run
    def save_decision(self, case_id: str, d: Decision) -> str:
        new_id = f"dec-{len(self.log) + 1}"
        self.log.append(StoredDecision(replace(d, id=new_id), f"2026-12-20T10:0{len(self.log)}:00Z"))
        return new_id

    # letters (ticket 01 of the Letter agent): the same stand-in doubles as the Outbox
    def case_contact(self, case_id: str) -> tuple[str, str]: return ("Sharma Traders", "asha@sharmatraders.example")

    def previous_letter(self, case_id: str) -> StoredLetter | None: return self.letters[-1][1] if self.letters else None

    def save_letter(self, case_id: str, letter: Letter) -> StoredLetter | None:
        if any(s.decision_id == letter.decision_id for _, s, _ in self.letters):
            return None
        stored = StoredLetter(f"l{len(self.letters) + 1}", letter.decision_id, letter.run, f"2026-12-20T10:0{len(self.letters)}:00+00:00", letter.outcome)
        self.letters.append((case_id, stored, letter))
        return stored

    def mark_letter(self, letter_id: str, status: str, attempts: int = 0, error: str | None = None) -> None: self.marked.append((letter_id, status))

    def start_new_run(self, case_id: str, from_run: int) -> None:
        self.run = from_run + 1
        self.opened.append(self.run)


def result_for(readings: list[Any]) -> Any:
    return verify(SHARMA, tuple(readings), as_of=AS_OF, registry=clean_registry())


def trdrs() -> list[Any]:
    return replaced(clean_readings(), "gst", gstin="24AAAFS1234K1ZH", legal_name="SHARMA TRDRS", trade_name="Sharma Trdrs", principal_place=ADDRESS)


def auto(readings: list[Any], store: MemoryDecisions | None = None, settings: Settings | None = None) -> tuple[Decision | None, MemoryDecisions]:
    store = store or MemoryDecisions()
    result = result_for(readings)
    return auto_decide(store, "c1", 1, result, tier_of(result), settings or Settings()), store


# ---- the agent --------------------------------------------------------------------------------------------------

def test_a_verified_run_is_approved_automatically_and_the_decision_is_recorded() -> None:
    decision, store = auto(clean_readings())

    assert decision is not None and (decision.decision, decision.by, decision.auto, decision.tier) == ("approve", "Agent", True, "verified")
    assert store.log[0].decision == decision and decision.id == "dec-1" and store.opened == []


def test_a_low_risk_run_whose_differences_are_close_enough_is_approved() -> None:
    decision, _ = auto(trdrs())  # similarity 0.92, above the 0.85 floor

    assert decision is not None and decision.decision == "approve" and decision.tier == "low"


def test_a_low_risk_run_that_is_not_close_enough_asks_for_documents_and_opens_a_new_run() -> None:
    decision, store = auto(trdrs(), settings=Settings(closeness_floor=0.97))

    assert decision is not None and decision.decision == "more" and decision.tier == "low"
    assert "spelling of the business name" in decision.reason and "Sharma" not in decision.reason and "TRDRS" not in decision.reason.upper()
    assert store.opened == [2]


def test_the_agent_never_rejects_and_never_decides_medium_or_high_risk() -> None:
    medium = replaced(clean_readings(), "trade_licence", business_name="Sharma Traders", address=ADDRESS, valid_until="30/06/2025")
    high = replaced(clean_readings(), "gst", gstin="24AAAFS1234K1ZH", legal_name="SHARMA HARDWARE", trade_name="Sharma Hardware", principal_place=ADDRESS)
    for readings in (medium, high):
        decision, store = auto(readings)
        assert decision is None and store.log == []


def test_the_agent_does_not_decide_a_case_that_already_has_a_final_decision() -> None:
    store = MemoryDecisions()
    store.log.append(StoredDecision(Decision("approve", "Priya", False, "medium", "Checked by hand.", 1), "2026-12-20T09:00:00Z"))

    decision, _ = auto(clean_readings(), store)

    assert decision is None and len(store.log) == 1


# ---- the operator -----------------------------------------------------------------------------------------------

def test_an_analyst_can_approve_request_documents_or_reject_with_a_reason() -> None:
    for choice in ("approve", "more", "reject"):
        store = MemoryDecisions(tiers={1: "high"})

        d = operator_decide(store, PRIYA, "c1", 1, choice, "Looked at the evidence.")

        assert (d.decision, d.by, d.auto, d.tier) == (choice, "Priya", False, "high")
        assert store.opened == ([2] if choice == "more" else [])


def test_a_reason_is_required_and_the_decision_must_be_one_of_the_three() -> None:
    store = MemoryDecisions()
    with pytest.raises(DecisionError, match="reason"):
        operator_decide(store, PRIYA, "c1", 1, "approve", "  ")
    with pytest.raises(DecisionError, match="approve"):
        operator_decide(store, PRIYA, "c1", 1, "maybe", "x")


def test_a_viewer_cannot_decide_and_a_run_that_was_not_handed_over_cannot_be_decided() -> None:
    with pytest.raises(DecisionError, match="analyst"):
        operator_decide(MemoryDecisions(), VIEWER, "c1", 1, "approve", "x")
    with pytest.raises(DecisionError, match="handed over"):
        operator_decide(MemoryDecisions(), PRIYA, "c1", 5, "approve", "x")


def test_an_operators_own_decision_is_final() -> None:
    store = MemoryDecisions()
    operator_decide(store, PRIYA, "c1", 1, "reject", "Not eligible.")

    with pytest.raises(DecisionError, match="final"):
        operator_decide(store, DEV, "c1", 1, "approve", "Changed my mind.")


def test_an_automatic_decision_can_be_reopened_and_both_stay_on_record() -> None:
    store = MemoryDecisions(tiers={1: "verified"})
    auto_decide(store, "c1", 1, result_for(clean_readings()), Tier("verified", ()), Settings())

    reopened = operator_decide(store, PRIYA, "c1", 1, "reject", "Spotted a problem the checks cannot see.")

    assert [(s.decision.decision, s.decision.by) for s in store.log] == [("approve", "Agent"), ("reject", "Priya")] and reopened.auto is False


def test_a_run_that_has_been_replaced_by_a_later_handed_over_run_cannot_be_decided() -> None:
    store = MemoryDecisions(handed_over_runs=(1, 2), tiers={1: "medium", 2: "medium"})

    with pytest.raises(DecisionError, match="newer"):
        operator_decide(store, PRIYA, "c1", 1, "approve", "x")
    assert operator_decide(store, PRIYA, "c1", 2, "approve", "x").run == 2


def test_the_decision_row_has_no_values_in_it() -> None:
    d = replace(Decision("approve", "Agent", True, "low", "ok", 1))

    assert set(vars(d)) == {"decision", "by", "auto", "tier", "reason", "run", "id"}


def _low(check_id: str, similarity: float) -> tuple[Any, Tier]:
    from checker.verification import CheckResult, VerificationResult

    result = VerificationResult(AS_OF, (CheckResult(check_id, "Names", "x", "bank", "needs_review", "close", {"a": "x", "b": "y"}, similarity),))
    return result, Tier("low", (f"{check_id}: needs_review",))


def test_a_name_that_is_a_different_word_is_not_approved_by_the_agent_even_though_it_is_close() -> None:
    for similarity in (0.889, 0.846):  # 'Rao Foods' against 'Rao Goods', 'Mehta Exports' against 'Mehta Imports'
        store = MemoryDecisions()
        result, tier = _low("business_name_agrees", similarity)

        decision = auto_decide(store, "c1", 1, result, tier, Settings())

        assert decision is not None and decision.decision == "more" and store.opened == [2]


def test_a_name_difference_that_is_only_a_slip_of_the_pen_is_still_approved() -> None:
    store = MemoryDecisions()
    result, tier = _low("business_name_agrees", 0.929)

    decision = auto_decide(store, "c1", 1, result, tier, Settings())

    assert decision is not None and decision.decision == "approve"


def test_addresses_have_their_own_floor_because_their_review_band_is_lower() -> None:
    for similarity, expected in ((0.86, "approve"), (0.80, "more")):
        result, tier = _low("address_agrees", similarity)

        decision = auto_decide(MemoryDecisions(), "c1", 1, result, tier, Settings())

        assert decision is not None and decision.decision == expected


def test_when_the_store_says_someone_else_just_decided_the_operator_is_told_it_is_final_and_the_agent_stands_down() -> None:
    class Racing(MemoryDecisions):
        def save_decision(self, case_id: str, d: Decision) -> str:
            raise DecisionConflict

    with pytest.raises(DecisionError, match="final"):
        operator_decide(Racing(), PRIYA, "c1", 1, "approve", "x")
    result = result_for(clean_readings())
    assert auto_decide(Racing(), "c1", 1, result, tier_of(result), Settings()) is None
