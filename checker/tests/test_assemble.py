"""Behaviour of Intake's `assemble`, tested only through its public interface."""

import dataclasses
from pathlib import Path

import pytest

from checker.intake import (
    ApplicationRecord,
    Conflict,
    ConflictValue,
    Declared,
    Flag,
    NotApplicable,
    Person,
    Reading,
    RefusedDeclaration,
    RequirementResult,
    UnknownBusinessType,
    assemble,
)
from checker.intake.cli import main

ASHA = Person("Asha Sharma", "partner")
RAVI = Person("Ravi Sharma", "partner")


def declared(business_type: str = "partnership", people: tuple[Person, ...] = (ASHA, RAVI)) -> Declared:
    return Declared(business_type=business_type, business_name="Sharma Traders", people=people)


def doc(document_type: str, person: str | None = None, **kwargs: object) -> Reading:
    name = document_type + (f"-{person.split()[0].lower()}" if person else "") + ".pdf"
    return Reading(document_type=document_type, file_name=name, person=person, **kwargs)  # type: ignore[arg-type]


def clean_partnership_pack() -> tuple[Reading, ...]:
    entity = [
        doc("partnership_deed", business_name="Sharma Traders", named_people=("Asha Sharma", "Ravi Sharma")),
        doc("firm_reg", business_name="Sharma Traders"),
        doc("entity_pan", business_name="Sharma Traders"),
        doc("application_form", business_name="Sharma Traders"),
        doc("gst", business_name="Sharma Traders"),
        doc("premises_proof", business_name="Sharma Traders"),
        doc("authority_letter", business_name="Sharma Traders"),
    ]
    people = [doc(kind, person=p) for p in ("Asha Sharma", "Ravi Sharma") for kind in ("identity_doc", "person_pan")]
    return tuple(entity + people)


def status(record: ApplicationRecord, requirement_id: str) -> str:
    return next(r.status for r in record.requirements if r.id == requirement_id)


def test_clean_partnership_pack_is_complete() -> None:
    record = assemble(declared(), clean_partnership_pack())

    assert record.complete is True
    assert record.flags == ()
    assert record.conflicts == ()


def test_empty_pack_lists_every_requirement_as_missing() -> None:
    record = assemble(declared(), ())

    assert record.complete is False
    assert status(record, "rbi:partnership_deed") == "missing"
    assert status(record, "bank:gst") == "missing"
    assert status(record, "rbi:identity_doc|Asha Sharma") == "missing"
    assert status(record, "rbi:person_pan|Ravi Sharma") == "missing"
    assert {r.status for r in record.requirements if r.id != "rbi:people"} == {"missing"}


KAVERI = Person("Kaveri Desai", "proprietor")


def proprietor_basics() -> tuple[Reading, ...]:
    return (
        doc("application_form", business_name="Sharma Traders"),
        doc("premises_proof", business_name="Sharma Traders"),
        doc("identity_doc", person="Kaveri Desai"),
        doc("person_pan", person="Kaveri Desai"),
    )


def test_proprietor_needs_any_two_business_proofs_and_one_udyam_file_counts_for_both_lists() -> None:
    one_proof = proprietor_basics() + (doc("udyam", business_name="Sharma Traders"),)
    two_proofs = one_proof + (doc("shop_est", business_name="Sharma Traders"),)

    short = assemble(declared("proprietorship", (KAVERI,)), one_proof)
    enough = assemble(declared("proprietorship", (KAVERI,)), two_proofs)

    assert status(short, "rbi:business_proof") == "missing"
    assert next(r.detail for r in short.requirements if r.id == "rbi:business_proof") == "1 of 2 uploaded"
    assert status(short, "bank:udyam") == "met"
    assert short.complete is False
    assert status(enough, "rbi:business_proof") == "met"
    assert enough.complete is True


def test_proprietor_does_not_need_a_gst_certificate() -> None:
    record = assemble(declared("proprietorship", (KAVERI,)), ())

    assert all("gst" not in r.id for r in record.requirements)


def test_llp_requirements_are_all_bank_practice_with_no_rbi_entity_list() -> None:
    record = assemble(declared("llp", (ASHA,)), ())
    entity = [r for r in record.requirements if "|" not in r.id and r.id != "rbi:people"]

    assert {r.tag for r in entity} == {"bank"}
    assert "bank:llp_agreement" in {r.id for r in entity}


def test_private_limited_needs_incorporation_papers_and_opc_also_needs_the_nominee_consent() -> None:
    private = {r.id for r in assemble(declared("private_limited", (ASHA,)), ()).requirements}
    opc = {r.id for r in assemble(declared("opc", (ASHA,)), ()).requirements}

    assert {"rbi:cert_inc", "rbi:moa", "rbi:aoa", "rbi:entity_pan", "rbi:resolution"} <= private
    assert "bank:nominee_consent" not in private
    assert opc == private | {"bank:nominee_consent"}


def test_an_unsupported_business_type_is_a_rejected_input() -> None:
    with pytest.raises(UnknownBusinessType):
        assemble(declared("hindu_undivided_family", (ASHA,)), ())


def pack_without(*document_types: str) -> tuple[Reading, ...]:
    return tuple(r for r in clean_partnership_pack() if r.document_type not in document_types)


def test_a_bank_requirement_can_be_declared_not_applicable_and_is_recorded_as_a_flag() -> None:
    waiver = NotApplicable("bank:gst", "BELOW_GST_THRESHOLD")

    record = assemble(declared(), pack_without("gst"), (waiver,))

    assert status(record, "bank:gst") == "not_applicable"
    assert record.complete is True
    assert [(f.code, f.subject) for f in record.flags] == [("NOT_APPLICABLE_DECLARED", "bank:gst")]
    assert record.refused_declarations == ()


def test_an_rbi_requirement_with_no_legal_alternative_cannot_be_waived() -> None:
    record = assemble(declared(), pack_without("entity_pan"), (NotApplicable("rbi:entity_pan", "NOT_YET_ISSUED"),))

    assert status(record, "rbi:entity_pan") == "missing"
    assert record.complete is False
    assert [(d.requirement_id, d.code) for d in record.refused_declarations] == [("rbi:entity_pan", "NA_NOT_ALLOWED")]
    assert record.flags == ()


def test_an_rbi_requirement_is_waived_only_through_its_legal_alternative() -> None:
    wrong = assemble(declared(), pack_without("person_pan"), (NotApplicable("rbi:person_pan|Asha Sharma", "NOT_YET_ISSUED"),))
    right = assemble(declared(), pack_without("firm_reg"), (NotApplicable("rbi:firm_reg", "UNREGISTERED_FIRM"),))
    form_60 = assemble(
        declared(), tuple(r for r in clean_partnership_pack() if r != doc("person_pan", person="Asha Sharma")),
        (NotApplicable("rbi:person_pan|Asha Sharma", "FORM_60_INSTEAD"),),
    )

    assert status(wrong, "rbi:person_pan|Asha Sharma") == "missing"
    assert status(right, "rbi:firm_reg") == "not_applicable"
    assert status(form_60, "rbi:person_pan|Asha Sharma") == "not_applicable"


def test_declaring_not_applicable_for_a_document_that_was_uploaded_is_refused_as_not_needed() -> None:
    record = assemble(declared(), clean_partnership_pack(), (NotApplicable("bank:gst", "BELOW_GST_THRESHOLD"),))

    assert status(record, "bank:gst") == "met"
    assert [d.code for d in record.refused_declarations] == ["NOT_NEEDED"]
    assert record.flags == ()


def test_a_declaration_for_an_unknown_requirement_is_refused() -> None:
    record = assemble(declared(), (), (NotApplicable("bank:no_such_thing", "NOT_YET_ISSUED"),))

    assert [d.code for d in record.refused_declarations] == ["UNKNOWN_REQUIREMENT"]


def test_a_set_of_alternatives_cannot_be_waived() -> None:
    record = assemble(declared("proprietorship", (KAVERI,)), (), (NotApplicable("rbi:business_proof", "NOT_YET_ISSUED"),))

    assert status(record, "rbi:business_proof") == "missing"
    assert [d.code for d in record.refused_declarations] == ["NA_NOT_ALLOWED"]


def test_a_document_that_belongs_to_another_business_type_raises_a_flag_but_does_not_stop_the_case() -> None:
    pack = proprietor_basics() + (doc("partnership_deed", business_name="Sharma Traders"),)

    record = assemble(declared("proprietorship", (KAVERI,)), pack)

    assert [(f.code, f.subject) for f in record.flags] == [("TYPE_MISMATCH", "partnership_deed")]


def test_changing_the_declared_type_recalculates_flags_from_the_same_uploads() -> None:
    pack = proprietor_basics() + (doc("partnership_deed", business_name="Sharma Traders"),)

    as_partnership = assemble(declared("partnership", (KAVERI,)), pack)

    assert [f.code for f in as_partnership.flags] == []
    assert status(as_partnership, "rbi:partnership_deed") == "met"


def test_a_person_named_in_documents_but_missing_from_the_declared_list_is_flagged_once() -> None:
    deed = doc(
        "partnership_deed", business_name="Sharma Traders",
        named_people=("Asha Sharma", "Ravi Sharma", "Mohan Verma"),
    )
    pack = tuple(deed if r.document_type == "partnership_deed" else r for r in clean_partnership_pack())
    pack += (doc("identity_doc", person="Mohan Verma"),)

    record = assemble(declared(), pack)

    assert [(f.code, f.subject, f.documents) for f in record.flags] == [
        ("PERSON_NOT_LISTED", "Mohan Verma", ("identity_doc", "partnership_deed"))
    ]
    assert record.complete is True


def test_people_are_matched_ignoring_case_and_punctuation() -> None:
    pack = clean_partnership_pack() + (doc("itr", business_name="Sharma Traders", named_people=("ASHA  sharma.",)),)

    assert assemble(declared(), pack).flags == ()


def test_documents_that_disagree_on_the_business_name_keep_both_values() -> None:
    pack = tuple(
        doc("application_form", business_name="Sharma Traders & Co") if r.document_type == "application_form" else r
        for r in clean_partnership_pack()
    )

    record = assemble(declared(), pack)

    (conflict,) = record.conflicts
    assert conflict.field == "business_name"
    assert {(v.document_type, v.value) for v in conflict.values} >= {
        ("application_form", "Sharma Traders & Co"),
        ("gst", "Sharma Traders"),
    }
    assert record.complete is True


def test_name_differences_in_case_spacing_and_punctuation_are_not_conflicts() -> None:
    pack = tuple(
        doc("gst", business_name="SHARMA  TRADERS.") if r.document_type == "gst" else r
        for r in clean_partnership_pack()
    )

    assert assemble(declared(), pack).conflicts == ()


def test_documents_agreeing_with_each_other_are_not_conflicts_even_if_they_differ_from_the_declared_name() -> None:
    record = assemble(
        Declared("partnership", "Typed Name", (ASHA, RAVI)), clean_partnership_pack()
    )

    assert record.conflicts == ()


def test_a_model_claiming_the_pack_is_complete_changes_nothing() -> None:
    liar = tuple(
        Reading("application_form", "application_form.pdf", business_name="Sharma Traders", model_says_complete=True)
        if r.document_type == "application_form"
        else r
        for r in pack_without("gst", "premises_proof")
    )

    record = assemble(declared(), liar)

    assert record.complete is False
    assert status(record, "bank:gst") == "missing"


def test_the_record_has_no_confidence_score_and_no_verified_status() -> None:
    def field_names(cls: type) -> set[str]:
        names: set[str] = set()
        for f in dataclasses.fields(cls):
            names.add(f.name)
        return names

    names: set[str] = set()
    for cls in (ApplicationRecord, RequirementResult, Flag, Conflict, ConflictValue, RefusedDeclaration):
        names |= field_names(cls)
    record = assemble(declared(), clean_partnership_pack())

    assert not any(word in n for n in names for word in ("confidence", "score", "verified"))
    assert {r.status for r in record.requirements} <= {"met", "missing", "not_applicable"}


def test_two_files_for_the_same_slot_are_a_caller_error_because_the_latest_one_must_be_chosen_first() -> None:
    twice = clean_partnership_pack() + (doc("gst", business_name="Sharma Traders"),)

    with pytest.raises(ValueError, match="gst"):
        assemble(declared(), twice)


def test_the_command_prints_the_record_for_a_json_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    case = tmp_path / "case.json"
    case.write_text(
        '{"declared": {"business_type": "partnership", "business_name": "Sharma Traders",'
        ' "people": [{"name": "Asha Sharma", "role": "partner"}]}, "readings": [], "not_applicable": []}'
    )

    main([str(case)])

    out = capsys.readouterr().out
    assert "NOT COMPLETE" in out
    assert "[missing] RBI" in out
    assert "Partnership deed" in out
