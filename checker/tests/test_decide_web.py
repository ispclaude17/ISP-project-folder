"""The decide router: who may decide, and that every decision goes through `operator_decide`."""

import json
from typing import Any

from checker.intake.service import ServiceError
from checker.verification.decide_web import DecideDeps, run_decide
from checker.verification.lifecycle import Analyst

from tests.test_decisions import MemoryDecisions

PEOPLE = {"tok-priya": Analyst("a1", "Priya", "analyst"), "tok-vik": Analyst("v1", "Vik", "viewer")}


def deps(store: MemoryDecisions | None = None) -> tuple[DecideDeps, MemoryDecisions]:
    store = store or MemoryDecisions(tiers={1: "high"})

    def analyst_for(token: str) -> Analyst:
        if token not in PEOPLE:
            raise ServiceError("please sign in again", 401)
        return PEOPLE[token]

    return DecideDeps(analyst_for, lambda: store), store


def call(d: DecideDeps, token: str | None, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    return run_decide(f"Bearer {token}" if token else None, json.dumps(body).encode(), d)


GOOD = {"case_id": "c1", "run": 1, "decision": "reject", "reason": "Not eligible."}


def test_it_needs_a_sign_in_and_an_analyst_role() -> None:
    d, store = deps()
    assert call(d, None, GOOD)[0] == 401 and call(d, "nobody", GOOD)[0] == 401
    assert call(d, "tok-vik", GOOD)[0] == 403 and store.log == []


def test_an_analyst_decision_is_recorded_and_returned() -> None:
    d, store = deps()

    status, out = call(d, "tok-priya", GOOD)

    assert status == 200 and out["decision"] == {"decision": "reject", "by": "Priya", "auto": False, "tier": "high", "reason": "Not eligible.", "run": 1, "id": "dec-1"}
    assert len(store.log) == 1


def test_a_request_for_documents_reports_the_new_run() -> None:
    d, store = deps()

    status, out = call(d, "tok-priya", {**GOOD, "decision": "more", "reason": "Send a current licence."})

    assert status == 200 and out["new_run"] == 2 and store.opened == [2]


def test_refusals_come_back_as_conflicts_and_bad_bodies_as_400() -> None:
    d, _ = deps()
    call(d, "tok-priya", GOOD)

    assert call(d, "tok-priya", {**GOOD, "decision": "approve"})[0] == 409  # an operator's decision is final
    assert call(d, "tok-priya", {"case_id": "c1"})[0] == 400
    assert call(d, "tok-priya", {**GOOD, "run": "one"})[0] == 400
    assert run_decide("Bearer tok-priya", b"not json", d)[0] == 400


def test_an_operators_decision_also_creates_its_letter_and_a_reopen_replaces_the_earlier_one() -> None:
    d, store = deps(MemoryDecisions(tiers={1: "verified"}))
    from checker.verification.decisions import auto_decide
    from checker.verification.verify import Settings
    from checker.verification.tiers import Tier
    from checker.verification.models import VerificationResult
    from datetime import date

    auto_decide(store, "c1", 1, VerificationResult(date(2026, 12, 20), ()), Tier("verified", ()), Settings())
    from checker.verification.letters import issue_letter, LetterSettings, OutboxBackend
    issue_letter(store, "c1", store.log[0].decision, LetterSettings("A", "a@x.test", "http://s", "f"), OutboxBackend())

    status, out = call(d, "tok-priya", GOOD)

    assert status == 200 and len(store.letters) == 2
    assert store.letters[1][2].outcome == "reject" and store.letters[1][2].replaces == "l1" and "replaces our email" in store.letters[1][2].body_text
    assert out["letter"] == {"id": "l2", "state": "recorded"}


def test_a_failing_letter_does_not_change_the_decision_answer() -> None:
    d, store = deps()
    store.save_letter = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))  # type: ignore[method-assign]

    status, out = call(d, "tok-priya", GOOD)

    assert status == 200 and out["decision"]["decision"] == "reject" and "letter" not in out and len(store.log) == 1


def test_an_operators_letter_is_worded_by_the_model_and_a_failure_falls_back_to_the_template() -> None:
    from checker.verification.letters import Wording

    class Words:
        def __init__(self, fail: bool) -> None:
            self.fail = fail

        def word(self, outcome: str) -> Wording:
            if self.fail:
                raise TimeoutError
            return Wording("Thank you for applying. After looking at your application we are unable to go ahead with it.", "We appreciate the time you took to apply.")

    for fail, wording, note in ((False, "model", None), (True, "template", "MODEL_TIMEOUT")):
        d, store = deps()
        d = DecideDeps(d.analyst_for, d.store, lambda fail=fail: Words(fail))  # type: ignore[misc]

        status, _ = call(d, "tok-priya", GOOD)

        letter = store.letters[0][2]
        assert status == 200 and letter.wording == wording and letter.wording_note == note
