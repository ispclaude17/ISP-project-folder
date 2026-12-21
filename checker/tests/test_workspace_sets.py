"""The fifteen Workspace applications behave as designed: their tiers, and two rule suggestions from the shared differences."""

from datetime import date

from checker.intake import Declared, Pack, Person, assemble
from checker.intake.demo_reader import LabelledLineModel
from checker.verification import InMemoryRegistry, Settings, verify
from checker.verification.heuristic_proposer import HeuristicProposer
from checker.verification.lifecycle import RuleBook, StoredCheck, StoredRun
from checker.verification.tiers import tier_of
from tests.workspace_sets import ENTITIES, Entity, pdf_for


def run_entity(e: Entity):  # type: ignore[no-untyped-def]
    pack = Pack(model=LabelledLineModel())
    for slot in e.slots:
        assert pack.upload(pdf_for(e, slot), slot).status == "added"
    declared = Declared(e.kind, e.name, tuple(Person(p, "partner" if e.kind == "partnership" else "director") for p in e.people))
    record = assemble(declared, pack.readings())
    assert record.complete
    registry = InMemoryRegistry([r for x in ENTITIES for r in x.registry()])
    return verify(declared, pack.readings(), as_of=date(2026, 12, 21), registry=registry, settings=Settings(), record=record)


def test_each_application_lands_in_the_tier_it_was_designed_for() -> None:
    tiers = {e.n: tier_of(run_entity(e)).name for e in ENTITIES}

    assert [tiers[n] for n in (1, 2, 3, 4)] == ["verified"] * 4
    assert [tiers[n] for n in (5, 6, 7, 8)] == ["low"] * 4
    assert [tiers[n] for n in (9, 10, 11, 12)] == ["medium"] * 4  # the name differs on the GST certificate: an operator decides
    assert tiers[13] == "medium" and tiers[14] == "high" and tiers[15] == "high"


def test_the_shared_differences_raise_two_rule_suggestions() -> None:
    runs = []
    for e in ENTITIES:
        result = run_entity(e)
        runs.append(StoredRun(f"r{e.n}", f"c{e.n}", e.kind, False, e.people, frozenset(),
                              tuple(StoredCheck(c.id, c.status, c.values) for c in result.checks)))
    book = RuleBook()

    book.find_suggestions(runs, HeuristicProposer())

    assert sorted((r.find, r.replace) for r in book.pending()) == [("indl dev", "industrial development"), ("inds", "industries")]
