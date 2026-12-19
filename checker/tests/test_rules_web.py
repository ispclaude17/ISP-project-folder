"""The rules router: who may do what, and that every action goes through the rule book."""

import json
from datetime import UTC, datetime
from typing import Any

from checker.intake.service import ServiceError
from checker.verification import Settings
from checker.verification.lifecycle import Analyst, ProposalRequest, ProposedRule, RuleBook, StoredCheck, StoredRun
from checker.verification.rules_web import RulesDeps, run_rules

PRIYA, DEV, VIEWER = Analyst("a1", "Priya", "analyst"), Analyst("a2", "Dev", "analyst"), Analyst("v1", "Vik", "viewer")
PEOPLE = {"tok-priya": PRIYA, "tok-dev": DEV, "tok-vik": VIEWER}


def runs() -> list[StoredRun]:
    def one(case: str, a: str, b: str) -> StoredRun:
        return StoredRun(f"run-{case}", case, "partnership", False, ("Asha Sharma",), frozenset(), (StoredCheck("business_name_agrees", "needs_review", {"x": a, "y": b}),))

    return [one("c1", "Sharma Trdrs", "Sharma Traders"), one("c2", "Patel Trdrs", "Patel Traders"), one("c3", "Rao Trdrs", "Rao Traders")]


class Proposer:
    def propose(self, request: ProposalRequest) -> ProposedRule | None:
        return ProposedRule("abbreviation", request.b, request.a)


def deps() -> RulesDeps:
    book = RuleBook(settings=Settings(), clock=lambda: datetime(2026, 12, 20, tzinfo=UTC))

    def analyst_for(token: str) -> Analyst:
        if token not in PEOPLE:
            raise ServiceError("please sign in again", 401)
        return PEOPLE[token]

    return RulesDeps(analyst_for=analyst_for, book=lambda: book, stored_runs=runs, proposer=Proposer())


def call(d: RulesDeps, action: str, token: str | None, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    return run_rules(action, f"Bearer {token}" if token else None, json.dumps(body).encode(), d)


def test_nothing_works_without_a_sign_in_and_staff_who_are_not_analysts_can_read_but_not_act() -> None:
    d = deps()
    assert call(d, "suggest", None, {})[0] == 401
    assert call(d, "suggest", "nobody", {})[0] == 401
    assert call(d, "suggest", "tok-vik", {})[0] == 403
    assert call(d, "approve", "tok-vik", {"rule_id": "R-1", "why": "x"})[0] == 403


def test_suggest_then_preview_then_approve_goes_through_the_rule_book_and_makes_a_version() -> None:
    d = deps()

    status, out = call(d, "suggest", "tok-priya", {})
    assert status == 200 and [r["id"] for r in out["pending"]] == ["R-1"]
    status, preview = call(d, "preview", "tok-priya", {"rule_id": "R-1"})
    assert status == 200 and len(preview["moved"]) == 3 and preview["blocked"] is False
    status, done = call(d, "approve", "tok-dev", {"rule_id": "R-1", "why": "Plain abbreviation."})

    assert status == 200 and done["rule"]["status"] == "approved" and done["version"] == 1
    assert d.book().versions()[0].who == "Dev"


def test_a_refused_action_comes_back_as_a_conflict_with_the_reason() -> None:
    d = deps()
    call(d, "suggest", "tok-priya", {})

    status, out = call(d, "approve", "tok-priya", {"rule_id": "R-1", "why": " "})

    assert status == 409 and "reason" in out["error"]
    assert call(d, "approve", "tok-priya", {"rule_id": "R-99", "why": "x"})[0] == 404


def test_reject_edit_and_switch_off_are_routed_and_need_a_reason() -> None:
    d = deps()
    call(d, "suggest", "tok-priya", {})
    call(d, "approve", "tok-dev", {"rule_id": "R-1", "why": "ok"})

    status, edited = call(d, "edit", "tok-priya", {"rule_id": "R-1", "field_kind": "either", "business_type": None, "why": "wider"})
    assert status == 200 and edited["rule"]["status"] == "pending" and edited["rule"]["field_kind"] == "either"
    assert call(d, "switch_off", "tok-priya", {"rule_id": "R-1", "why": "No longer wanted."})[1]["rule"]["status"] == "off"
    assert call(d, "reject", "tok-priya", {"rule_id": "R-1", "why": ""})[0] == 409
    assert call(d, "nonsense", "tok-priya", {})[0] == 404
