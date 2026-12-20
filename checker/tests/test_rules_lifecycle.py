"""The rule lifecycle: suggestion, replay, approval, versions, switch-off."""

import dataclasses
from collections.abc import Callable
from datetime import UTC, datetime

from typing import Any

import pytest

from checker.verification import Settings
from checker.verification.lifecycle import (
    Analyst, ProposalRequest, ProposedRule, RuleBook, RuleError, StoredCheck, StoredRun, replay,
)
from checker.verification.rules import Rule, RuleSet, risk_of

PRIYA, DEV, MEERA = Analyst("a1", "Priya", "analyst"), Analyst("a2", "Dev", "analyst"), Analyst("a3", "Meera", "analyst")
VIEWER = Analyst("v1", "Vik", "viewer")


def run_of(case: str, a: str, b: str, *, status: str = "needs_review", planted: bool = False, btype: str = "partnership",
           people: tuple[str, ...] = ("Asha Sharma",), handled: frozenset[str] = frozenset({"a9"})) -> StoredRun:
    check = StoredCheck("business_name_agrees", status, {"application_form": a, "gst": b})
    return StoredRun(f"run-{case}", case, btype, planted, people, handled, (check,))


def three_cases(a: str = "Sharma Trdrs", b: str = "Sharma Traders") -> list[StoredRun]:
    return [run_of("c1", a, b), run_of("c2", "Patel Trdrs", "Patel Traders"), run_of("c3", "Rao Trdrs", "Rao Traders")]


class Proposes:
    """Stand-in model: always proposes `abbreviation` for the pair it is shown, and records what it was shown."""

    def __init__(self, type_: str = "abbreviation", swap: tuple[str, str] | None = None) -> None:
        self.type_, self.swap = type_, swap
        self.seen: list[ProposalRequest] = []

    def propose(self, request: ProposalRequest) -> ProposedRule | None:
        self.seen.append(request)
        find, replace = self.swap or (request.a, request.b)
        return ProposedRule(self.type_, find, replace)


class Book(RuleBook):
    def __init__(self) -> None:
        self.ticks = 0
        super().__init__(settings=Settings(), clock=self._now)

    def _now(self) -> datetime:
        self.ticks += 1
        return datetime(2026, 12, 20, 9, self.ticks, tzinfo=UTC)


def suggested(book: Book, runs: list[StoredRun] | None = None, model: Proposes | None = None) -> str:
    book.find_suggestions(runs or three_cases(), model or Proposes())
    (pending,) = [r for r in book.pending()]
    return pending.id


# ---- suggestion -----------------------------------------------------------------------------------------------

def test_a_pair_seen_in_three_different_cases_becomes_a_suggestion_but_two_do_not() -> None:
    book = Book()
    book.find_suggestions(three_cases()[:2], Proposes())
    assert book.pending() == []

    book.find_suggestions(three_cases(), Proposes())
    (pending,) = book.pending()
    assert (pending.find, pending.replace, pending.type) == ("traders", "trdrs", "abbreviation")  # the pair, in sorted order, as the stand-in proposes it
    assert (pending.field_kind, pending.business_type, pending.cases) == ("name", "partnership", 3)  # narrowest scope that fits


def test_the_same_case_three_times_is_still_one_case() -> None:
    runs = [run_of("c1", "Sharma Trdrs", "Sharma Traders")] * 3
    book = Book()

    book.find_suggestions(runs, Proposes())

    assert book.pending() == []


def test_the_model_sees_only_the_fragment_pair_and_its_field_kind() -> None:
    model, book = Proposes(), Book()

    book.find_suggestions(three_cases(), model)

    assert {(r.kind, frozenset((r.a, r.b))) for r in model.seen} == {("name", frozenset(("trdrs", "traders")))}
    shown = repr(model.seen).lower()
    assert "sharma" not in shown and "patel" not in shown and "rao" not in shown


def test_a_fragment_longer_than_three_words_is_never_sent() -> None:
    runs = [run_of(f"c{i}", f"one two three four {chr(97 + i)}", f"five six seven eight {chr(97 + i)}") for i in range(3)]
    model, book = Proposes(), Book()

    book.find_suggestions(runs, model)

    assert model.seen == [] and book.pending() == []


def test_a_fragment_with_digits_a_token_or_a_declared_persons_word_is_never_sent() -> None:
    cases = {
        "digits": [run_of(f"c{i}", f"Shop {i}1 A", f"Shop {i}1 B 22") for i in range(3)],
        "token": [run_of(f"c{i}", f"Acme [PAN_{i}]", f"Acme [GSTIN_{i}]") for i in range(3)],
        "person": [run_of(f"c{i}", f"Biz{chr(97 + i)} Asha", f"Biz{chr(97 + i)} Ashaa", people=("Asha Sharma",)) for i in range(3)],
    }
    for name, runs in cases.items():
        model, book = Proposes(), Book()

        book.find_suggestions(runs, model)

        assert model.seen == [] and book.pending() == [], name


def test_a_proposal_outside_the_closed_list_or_wider_than_the_pair_is_discarded() -> None:
    for model in (Proposes("regex"), Proposes(swap=("traders", "traders and sons")), Proposes(swap=("sharma", "x"))):
        book = Book()

        book.find_suggestions(three_cases(), model)

        assert book.pending() == []


def test_a_pair_that_is_already_a_rule_or_a_suggestion_is_not_suggested_twice() -> None:
    book = Book()
    book.find_suggestions(three_cases(), Proposes())
    book.find_suggestions(three_cases(), Proposes())

    assert len(book.pending()) == 1


# ---- replay -----------------------------------------------------------------------------------------------------

def rule(find: str = "trdrs", replace: str = "traders", **kw: Any) -> Rule:
    return dataclasses.replace(Rule("R-X", "abbreviation", find, replace, "name", None, "x"), **kw)


def test_replay_lists_what_moved_and_how_many_planted_mismatches_are_still_caught() -> None:
    honest = three_cases()
    planted = [run_of("p1", "Mehta Hardware", "Mehta Traders", status="mismatch", planted=True),
               run_of("p2", "Shah Trdrs Sons Exports", "Shah Traders", status="needs_review", planted=True)]
    result = replay(RuleSet(1, (rule(),)), honest + planted[:1], Settings())

    assert [(m.run_id, m.before, m.after) for m in result.moved] == [(f"run-{c}", "needs_review", "verified") for c in ("c1", "c2", "c3")]
    assert result.other_changes == () and (result.planted_total, result.planted_caught) == (1, 1) and not result.blocked


def test_replay_blocks_when_a_planted_mismatch_would_become_verified() -> None:
    planted = run_of("p1", "Sharma Trdrs", "Sharma Traders", planted=True)

    result = replay(RuleSet(1, (rule(),)), three_cases() + [planted], Settings())

    assert result.blocked and any("planted" in r for r in result.reasons) and result.planted_caught == 0


def test_replay_blocks_when_something_moves_anywhere_but_to_verified() -> None:
    before = run_of("c1", "Sharma Trdrs", "Sharma Traders", status="verified")  # verified earlier under another rule
    clash = RuleSet(2, (rule(), rule("trdrs", "trades", id="R-Y")))  # the two now disagree, so it falls back to needs_review

    result = replay(clash, [before], Settings())

    assert result.blocked and [(o.before, o.after) for o in result.other_changes] == [("verified", "needs_review")]


# ---- approval -----------------------------------------------------------------------------------------------------

def test_a_low_risk_rule_needs_one_analyst_and_creates_a_version_with_who_when_and_why() -> None:
    book = Book()
    rid = suggested(book)

    approved = book.approve(rid, PRIYA, "Plain abbreviation, seen three times.", three_cases())

    assert approved.status == "approved" and approved.id == "R-1" and approved.approver == "Priya"
    (v,) = book.versions()
    assert (v.number, v.action, v.rule_id, v.who, v.why) == (1, "approve", "R-1", "Priya", "Plain abbreviation, seen three times.")
    assert v.at.year == 2026 and book.current().version == 1 and [r.id for r in book.current().rules] == ["R-1"]


def test_a_rule_is_not_applied_until_it_is_approved() -> None:
    book = Book()
    suggested(book)

    assert book.current().rules == () and book.current().version == 0


def test_a_medium_or_high_risk_rule_needs_a_second_different_analyst() -> None:
    book = Book()
    book.find_suggestions(three_cases() + [run_of("c4", "Iyer Trdrs", "Iyer Traders", btype="llp")], Proposes())
    (pending,) = book.pending()
    assert risk_of(pending) == "medium"

    first = book.approve(pending.id, PRIYA, "Looks right.", three_cases())
    assert first.status == "pending" and book.current().rules == ()
    with pytest.raises(RuleError, match="different analyst"):
        book.approve(pending.id, PRIYA, "Again.", three_cases())
    done = book.approve(pending.id, DEV, "Agreed.", three_cases())

    assert done.status == "approved" and done.approver == "Priya and Dev"
    assert [v.number for v in book.versions()] == [1]  # one version: the rule only counts once it is live


def test_the_person_whose_case_produced_the_suggestion_can_never_approve_it() -> None:
    runs = [run_of(f"c{i}", f"B{chr(97 + i)} Trdrs", f"B{chr(97 + i)} Traders", handled=frozenset({"a1"})) for i in range(3)]
    book = Book()
    rid = suggested(book, runs)

    with pytest.raises(RuleError, match="produced the suggestion"):
        book.approve(rid, PRIYA, "Mine.", runs)
    assert book.approve(rid, DEV, "Fine.", runs).status == "approved"


def test_only_analysts_can_approve_reject_edit_or_switch_off() -> None:
    book = Book()
    rid = suggested(book)

    acts: list[Callable[[], object]] = [
        lambda: book.approve(rid, VIEWER, "x", three_cases()), lambda: book.reject(rid, VIEWER, "x"), lambda: book.switch_off(rid, VIEWER, "x"),
    ]
    for act in acts:
        with pytest.raises(RuleError, match="analyst"):
            act()


def test_approval_is_blocked_by_a_bad_replay_and_a_reason_is_required() -> None:
    book = Book()
    rid = suggested(book)
    planted = run_of("p1", "Sharma Trdrs", "Sharma Traders", planted=True)

    with pytest.raises(RuleError, match="replay"):
        book.approve(rid, PRIYA, "Try.", three_cases() + [planted])
    with pytest.raises(RuleError, match="reason"):
        book.approve(rid, PRIYA, " ", three_cases())
    assert book.current().rules == ()


def test_two_rules_that_conflict_are_refused_at_approval() -> None:
    book = Book()
    first = book.draft(PRIYA, "abbreviation", "trdrs", "traders", "name", "partnership", "Hand written.")
    book.approve(first.id, DEV, "ok", [])
    second = book.draft(PRIYA, "abbreviation", "trdrs", "trades", "name", "partnership", "Hand written.")

    with pytest.raises(RuleError, match="conflict"):
        book.approve(second.id, DEV, "ok", [])
    assert [r.id for r in book.current().rules] == ["R-1"]


def test_reject_records_a_reason_and_the_pair_is_not_suggested_again() -> None:
    book = Book()
    rid = suggested(book)

    book.reject(rid, PRIYA, "Not harmless.")
    book.find_suggestions(three_cases(), Proposes())

    assert book.pending() == [] and book.rejected()[0].reason == "Not harmless." and book.versions() == []


# ---- versions, edit and switch-off ---------------------------------------------------------------------------

def test_switching_a_rule_off_makes_a_new_version_and_old_versions_still_show_it_on() -> None:
    book = Book()
    rid = suggested(book)
    book.approve(rid, PRIYA, "ok", three_cases())

    book.switch_off(rid, DEV, "Caused a false pass.")

    assert [v.number for v in book.versions()] == [1, 2] and book.versions()[1].action == "switch_off"
    assert book.current().version == 2 and book.current().active("name", "partnership") == ()
    assert [r.status for r in book.at(1).rules] == ["approved"]  # old results never change


def test_editing_the_scope_takes_the_rule_back_to_pending_and_needs_approval_again() -> None:
    book = Book()
    rid = suggested(book)
    book.approve(rid, PRIYA, "ok", three_cases())

    edited = book.edit_scope(rid, DEV, "either", None, "Widen.")

    assert edited.status == "pending" and edited.field_kind == "either" and risk_of(edited) == "high"
    assert book.current().active("name", "partnership") == () and book.versions()[-1].action == "edit"


def test_the_model_has_no_field_in_which_to_approve_apply_or_write_a_status() -> None:
    assert [f.name for f in dataclasses.fields(ProposedRule)] == ["type", "find", "replace"]
    assert [f.name for f in dataclasses.fields(ProposalRequest)] == ["kind", "a", "b"]


def test_the_lifecycle_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(0)
    book = Book()
    rid = suggested(book)
    book.approve(rid, PRIYA, "ok", three_cases())
    book.switch_off(rid, DEV, "off")

    assert caplog.text == ""


def test_an_approvers_name_is_kept_whole_even_if_it_contains_the_word_and() -> None:
    book = Book()
    book.find_suggestions(three_cases() + [run_of("c4", "Iyer Trdrs", "Iyer Traders", btype="llp")], Proposes())
    (pending,) = book.pending()
    odd = Analyst("a7", "dev and ops", "analyst")

    book.approve(pending.id, odd, "first", three_cases())
    done = book.approve(pending.id, PRIYA, "second", three_cases())

    assert done.approver_names == ("dev and ops", "Priya") and done.approver == "dev and ops and Priya"


def test_the_analyst_who_drafted_a_rule_cannot_approve_it_and_ids_do_not_repeat_after_a_gap() -> None:
    book = Book()
    mine = book.draft(PRIYA, "abbreviation", "trdrs", "traders", "name", "partnership", "Hand written.")

    with pytest.raises(RuleError, match="produced the suggestion"):
        book.approve(mine.id, PRIYA, "Own rule.", [])
    book.reject(mine.id, DEV, "Not wanted.")
    assert book.draft(DEV, "abbreviation", "x", "y", "name", None, "next").id == "R-2"


def test_replay_counts_an_intake_name_conflict_that_the_rule_would_explain_and_ignores_one_it_would_not() -> None:
    def conflict(case: str, a: str, b: str) -> StoredRun:
        return StoredRun(f"run-{case}", case, "partnership", False, (), frozenset(), (StoredCheck("intake_conflict:business_name", "needs_review", {"gst": a, "form": b}),))

    result = replay(RuleSet(1, (rule(),)), [conflict("c1", "Sharma Trdrs", "Sharma Traders"), conflict("c2", "Sharma Traders Co", "Sharma Traders")], Settings())

    assert [m.run_id for m in result.moved] == ["run-c1"] and result.other_changes == ()
