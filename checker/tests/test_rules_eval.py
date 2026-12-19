"""The 40 made-up cases through the whole loop: suggest, replay, approve, re-run. Our own test data, not a real-world benchmark."""

from datetime import UTC, datetime

import pytest

from checker.verification import Settings
from checker.verification.lifecycle import Analyst, ProposalRequest, ProposedRule, RuleBook, RuleError, stored_run
from checker.verification.rules import RuleSet

from tests.cases40 import Case, cases, run_case

PRIYA, DEV = Analyst("a1", "Priya", "analyst"), Analyst("a2", "Dev", "analyst")


class NaiveProposer:
    """A stand-in model that proposes whatever it is shown: it has no idea which pairs are harmless."""

    def propose(self, request: ProposalRequest) -> ProposedRule | None:
        find, replace = sorted((request.a, request.b), key=len)
        return ProposedRule("spelling_variant" if " " in find else "abbreviation", find, replace)


def false_alarms(all_cases: list[Case], rules: RuleSet) -> int:
    return sum(
        any(c.status == "needs_review" for c in run_case(case, rules).checks) for case in all_cases if case.kind == "honest"
    )


def planted_caught(all_cases: list[Case], rules: RuleSet) -> int:
    return sum(
        any(c.status not in ("verified", "not_checked") for c in run_case(case, rules).checks) for case in all_cases if case.kind == "planted"
    )


def test_the_forty_cases_have_their_expected_statuses_written_down_and_hold_with_no_rules() -> None:
    all_cases = cases()
    assert (len(all_cases), sum(c.kind == "honest" for c in all_cases)) == (40, 20)
    for case in all_cases:
        result = {c.id: c.status for c in run_case(case, RuleSet()).checks}
        if case.kind == "planted":
            assert {k: result[k] for k in case.expect} == case.expect, case.case_id
        else:
            assert any(s == "needs_review" for s in result.values()), case.case_id  # every honest variant is a false alarm to begin with


def test_three_approved_rules_remove_the_false_alarms_and_every_planted_mismatch_is_still_caught(capsys: pytest.CaptureFixture[str]) -> None:
    all_cases = cases()
    book = RuleBook(settings=Settings(), clock=lambda: datetime(2026, 12, 20, tzinfo=UTC))
    stored = [stored_run(run_case(c, RuleSet()), run_id=c.case_id, case_id=c.case_id, business_type="partnership",
                         planted=c.kind == "planted", people=("Asha Sharma", "Ravi Sharma")) for c in all_cases]
    before_alarms, before_caught = false_alarms(all_cases, RuleSet()), planted_caught(all_cases, RuleSet())

    book.find_suggestions(stored, NaiveProposer())
    suggestions = {(r.find, r.replace): r for r in book.pending()}
    approved, blocked = [], []
    for (find, replace), rule in sorted(suggestions.items()):
        try:
            book.approve(rule.id, PRIYA, "Harmless spelling variant, seen in several cases.", stored)
            approved.append((find, replace))
        except RuleError as err:
            blocked.append((find, replace, str(err)))

    live = book.current()
    after_alarms, after_caught = false_alarms(all_cases, live), planted_caught(all_cases, live)
    print(f"\nsuggestions {sorted(suggestions)}\napproved {approved}\nblocked {[b[:2] for b in blocked]}"
          f"\nfalse alarms {before_alarms} -> {after_alarms} of 20; planted caught {before_caught} -> {after_caught} of 20; rule set v{live.version}")

    assert sorted(suggestions) == [("entprs", "enterprises"), ("srt gj", "surat gujarat"), ("traders", "trading"), ("trdrs", "traders")]
    assert len(approved) == 3 and [b[:2] for b in blocked] == [("traders", "trading")]
    assert "planted" in blocked[0][2]
    assert live.version == 3 and (before_alarms, after_alarms) == (20, 0)
    assert (before_caught, after_caught) == (20, 20)
    for case in all_cases:
        result = {c.id: c.status for c in run_case(case, live).checks}
        expected = case.expect if case.kind == "planted" else {k: "verified" for k in case.expect}
        assert {k: result[k] for k in expected} == expected, case.case_id
    honest = run_case(next(c for c in all_cases if c.kind == "honest"), live)
    assert any(c.applied_rules for c in honest.checks) and honest.rule_set_version == 3
