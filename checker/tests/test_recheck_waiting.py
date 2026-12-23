"""After a rule is approved, waiting applications it affects are checked again and the clean ones approved (ADR 0013)."""

from dataclasses import replace
from typing import Any

from checker.intake.service import recheck_waiting
from checker.verification import InMemoryRegistry
from checker.verification.lifecycle import StoredRun, stored_run
from checker.verification.rules import Rule, RuleSet
from tests.test_service import TODAY, FakeStore, full_pack, sharma_registry, submit

RULES = RuleSet(1, (Rule("R-1", "abbreviation", "trdrs", "traders", "name", None, approver="Priya"),))


def waiting(registry: InMemoryRegistry | None = None) -> tuple[FakeStore, list[tuple[int, StoredRun]]]:
    store = FakeStore(fail_decisions=True)  # leaves the handed-over run without a decision, as a waiting one is
    full_pack(store)
    store.case = replace(store.case, business_name="Sharma Trdrs")
    submit(store, registry)
    store.fail_decisions = False
    result = store.verifications[-1][2]
    return store, [(1, stored_run(result, run_id="r1", case_id="case-1", business_type="partnership"))]


def recheck(store: FakeStore, runs: list[tuple[int, StoredRun]], rules: RuleSet = RULES, **kw: Any) -> dict[str, Any]:
    return recheck_waiting(store, runs, kw.pop("registry", sharma_registry()), None, rules, today=lambda: TODAY, **kw)


def test_a_waiting_application_the_rule_clears_is_approved_and_told() -> None:
    store, runs = waiting()

    out = recheck(store, runs)

    assert out == {"checked": 1, "approved": ["Sharma Trdrs"], "left": 0}
    assert store.attempts == [1, 2] and [d.decision.decision for d in store.log] == ["approve"]
    assert len(store.letters) == 1


def test_an_application_no_rule_touches_is_not_checked_again() -> None:
    store, runs = waiting()

    assert recheck(store, runs, RuleSet())["checked"] == 0
    assert store.attempts == [1] and store.log == []


def test_one_with_something_else_wrong_is_checked_again_and_still_waits() -> None:
    no_gst = InMemoryRegistry([r for r in sharma_registry()._records.values() if r.source != "gstin"])
    store, runs = waiting(no_gst)

    out = recheck(store, runs, registry=no_gst)

    assert out == {"checked": 1, "approved": [], "left": 0} and store.log == []


def test_a_decided_application_is_left_alone() -> None:
    store, runs = waiting()
    recheck(store, runs)

    assert recheck(store, runs)["checked"] == 0 and len(store.log) == 1


def test_it_stops_when_its_time_is_up_and_says_how_many_are_left() -> None:
    store, runs = waiting()

    assert recheck(store, runs, budget=0) == {"checked": 0, "approved": [], "left": 1}
