"""A private limited company, not a partnership: its documents are read, assembled and verified with the same code."""

from datetime import date

from checker.intake import Declared, Pack, Person, assemble
from checker.intake.demo_reader import LabelledLineModel
from checker.verification import InMemoryRegistry, RegistryRecord, Settings, verify
from checker.verification.tiers import tier_of
from tests.company_packs import JR_ROADLINES, PATEL_SHAH_ASSOCIATES, SHAMSON_TRADELINK, Company, company_pack


def declared(company: Company) -> Declared:
    return Declared(company.kind, company.name, tuple(Person(name, "designated partner" if company.kind == "llp" else "director") for name in company.directors))


def registry_for(company: Company) -> InMemoryRegistry:
    records = [RegistryRecord("pan", company.pan, "pan-c", company.name.upper()),
               RegistryRecord("gstin", company.gstin, "gst-c", company.gst_legal_name, company.address)]
    records += [RegistryRecord("pan", pan, f"pan-{i}", name.upper()) for i, (name, (pan, _, _)) in enumerate(company.directors.items())]
    return InMemoryRegistry(records)


def run(company: Company, registry: InMemoryRegistry) -> tuple[bool, str]:
    pack = Pack(model=LabelledLineModel())
    outcomes = [pack.upload(file, slot).status for slot, file in company_pack(company).items()]
    assert set(outcomes) == {"added"}
    record = assemble(declared(company), pack.readings())
    result = verify(declared(company), pack.readings(), as_of=date(2026, 12, 21), registry=registry, settings=Settings(), record=record)
    return record.complete, tier_of(result).name


def test_a_clean_company_pack_is_complete_and_verified() -> None:
    complete, tier = run(JR_ROADLINES, registry_for(JR_ROADLINES))

    assert complete is True and tier == "verified"


def test_the_risky_company_pack_is_complete_but_high_risk() -> None:
    complete, tier = run(SHAMSON_TRADELINK, InMemoryRegistry([]))

    assert complete is True and tier == "high"


def test_a_clean_llp_pack_is_complete_and_verified() -> None:
    complete, tier = run(PATEL_SHAH_ASSOCIATES, registry_for(PATEL_SHAH_ASSOCIATES))

    assert complete is True and tier == "verified"


def test_the_people_check_shows_every_name_a_document_lists() -> None:
    pack = Pack(model=LabelledLineModel())
    for slot, file in company_pack(PATEL_SHAH_ASSOCIATES).items():
        pack.upload(file, slot)
    record = assemble(declared(PATEL_SHAH_ASSOCIATES), pack.readings())
    result = verify(declared(PATEL_SHAH_ASSOCIATES), pack.readings(), as_of=date(2026, 12, 21), registry=registry_for(PATEL_SHAH_ASSOCIATES), settings=Settings(), record=record)

    (check,) = [c for c in result.checks if c.id == "declared_people_agree"]
    assert check.values["llp_agreement"] == "Tejas Patel; Reena Shah"
