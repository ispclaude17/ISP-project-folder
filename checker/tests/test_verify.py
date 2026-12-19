"""Verification at its main seam: verify(declared, readings, as_of, registry) -> VerificationResult."""

import logging
from datetime import date

import pytest

from checker.intake.models import Reading
from checker.verification import Registry, Settings, VerificationResult, verify
from checker.verification.registry import InMemoryRegistry, RegistryRecord
from tests.verification_helpers import ADDRESS, SHARMA, clean_readings, clean_registry, reading, replaced, without

AS_OF = date(2026, 12, 19)


def run(readings: list[Reading], registry: Registry | None = None, settings: Settings | None = None) -> VerificationResult:
    return verify(SHARMA, tuple(readings), as_of=AS_OF, registry=registry or clean_registry(), settings=settings or Settings())


def status_of(result: VerificationResult, check_id: str) -> str:
    return next(c for c in result.checks if c.id == check_id).status


def test_a_clean_record_verifies_every_check_and_each_has_a_citation() -> None:
    result = run(clean_readings())

    assert result.as_of == AS_OF
    assert {c.status for c in result.checks} == {"verified"}
    assert all(c.citations for c in result.checks)
    assert {"pan_format", "gstin_valid", "pan_registry", "gstin_registry", "business_name_agrees", "address_agrees"} <= {
        c.id for c in result.checks
    }
    pan = next(c for c in result.checks if c.id == "pan_registry")
    assert {c.kind for c in pan.citations} == {"document", "registry"}


def test_every_check_for_the_business_type_appears_exactly_once_even_with_no_data() -> None:
    result = run([])

    ids = [c.id for c in result.checks]
    assert len(ids) == len(set(ids)) and "gstin_valid" in ids and "business_name_agrees" in ids
    assert {c.status for c in result.checks} == {"not_checked"}


def test_a_document_that_is_missing_is_not_checked_never_a_pass() -> None:
    result = run(without(clean_readings(), "gst"))

    assert status_of(result, "gstin_valid") == "not_checked"
    assert status_of(result, "gstin_registry") == "not_checked"
    assert status_of(result, "pan_format") == "verified"


@pytest.mark.parametrize("pan", ["AAAFS1234", "AAAXS1234K", "aaafs1234k", "AAAFS12345", ""])
def test_a_pan_with_the_wrong_shape_is_invalid(pan: str) -> None:
    result = run(replaced(clean_readings(), "entity_pan", pan=pan, entity_name="Sharma Traders"))

    assert status_of(result, "pan_format") == ("not_checked" if pan == "" else "invalid")


@pytest.mark.parametrize(
    ("gstin", "expected"),
    [
        ("27AAPFU0939F1ZV", "verified"),   # published example (python-stdnum docs)
        ("27ABCDE1234F1Z0", "verified"),   # made-up, check character computed by hand in the research file
        ("29AAAAA0000A1ZY", "verified"),
        ("27AAPFU0939F1ZX", "invalid"),    # wrong check character
        ("28AAPFU0939F1Z4", "invalid"),    # state code 28 is not in the confirmed list
        ("27AAPFU0939F1Y5", "invalid"),    # 14th character must be Z
        ("27AAPFU0939F1Z", "invalid"),     # too short
    ],
)
def test_the_gstin_structure_state_and_check_character(gstin: str, expected: str) -> None:
    result = run(replaced(clean_readings(), "gst", gstin=gstin, legal_name="SHARMA TRADERS", principal_place=ADDRESS))

    assert status_of(result, "gstin_valid") == expected


def test_a_record_that_is_not_in_the_register_is_a_mismatch_with_a_citation() -> None:
    result = run(clean_readings(), registry=InMemoryRegistry([]))

    check = next(c for c in result.checks if c.id == "pan_registry")
    assert check.status == "mismatch" and "No record" in check.why and check.citations


def test_a_register_name_that_is_close_but_not_identical_needs_review() -> None:
    registry = InMemoryRegistry(
        [RegistryRecord("pan", "AAAFS1234K", "pan-1", "SHARMA TRADERS"), RegistryRecord("pan", "ABCPS1234D", "p2", "ASHA SHARMA"),
         RegistryRecord("pan", "BCDPS2345E", "p3", "RAVI SHARMA"),
         RegistryRecord("gstin", "24AAAFS1234K1ZH", "gst-1", "SHARMA TRADERS AND SONS", ADDRESS)]
    )

    result = run(clean_readings(), registry=registry)

    check = next(c for c in result.checks if c.id == "gstin_registry")
    assert check.status == "needs_review" and check.similarity is not None and 0.70 <= check.similarity < 0.95


def test_a_register_name_that_is_a_different_business_is_a_mismatch() -> None:
    registry = InMemoryRegistry(
        [RegistryRecord("pan", "AAAFS1234K", "pan-1", "KAPOOR ELECTRICALS"), RegistryRecord("pan", "ABCPS1234D", "p2", "ASHA SHARMA"),
         RegistryRecord("pan", "BCDPS2345E", "p3", "RAVI SHARMA"), RegistryRecord("gstin", "24AAAFS1234K1ZH", "g1", "SHARMA TRADERS", ADDRESS)]
    )

    assert status_of(run(clean_readings(), registry=registry), "pan_registry") == "mismatch"


@pytest.mark.parametrize(
    ("a", "b"),
    [("Sharma Traders Pvt. Ltd.", "Sharma Traders Private Limited"), ("SHARMA  TRADERS", "sharma traders"), ("M/s Sharma Traders", "Sharma Traders")],
)
def test_harmless_differences_in_a_name_are_normalised_away(a: str, b: str) -> None:
    readings = [reading("partnership_deed", firm_name=a), reading("application_form", business_name=b)]

    assert status_of(run(readings), "business_name_agrees") == "verified"


def test_the_name_bands_are_read_from_settings() -> None:
    readings = replaced(clean_readings(), "partnership_deed", firm_name="Sharma Traders and Sons", address=ADDRESS)

    default = run(readings)
    strict = run(readings, settings=Settings(name_verified=0.999, name_review=0.99))

    assert status_of(default, "business_name_agrees") == "needs_review"
    assert status_of(strict, "business_name_agrees") == "mismatch"


def test_a_different_address_is_a_mismatch_and_an_almost_same_one_is_verified() -> None:
    far = run(replaced(clean_readings(), "premises_proof", holder_name="Sharma Traders", address="Plot 22, Navrangpura, Ahmedabad 380009"))
    near = run(replaced(clean_readings(), "premises_proof", holder_name="Sharma Traders", address="Shop 9, Ring Rd, Surat 395002"))

    assert status_of(far, "address_agrees") == "mismatch"
    assert status_of(near, "address_agrees") == "verified"


def test_the_declared_business_name_is_checked_against_the_documents() -> None:
    other = SHARMA.__class__("partnership", "Kapoor Electricals", SHARMA.people)

    result = verify(other, tuple(clean_readings()), as_of=AS_OF, registry=clean_registry(), settings=Settings())

    assert status_of(result, "declared_name_agrees") == "mismatch"
    assert status_of(run(clean_readings()), "declared_name_agrees") == "verified"


def test_values_and_columns_are_given_for_the_operator_view() -> None:
    check = next(c for c in run(clean_readings()).checks if c.id == "business_name_agrees")

    assert check.values["gst"] == "SHARMA TRADERS" and check.values["partnership_deed"] == "Sharma Traders"


def test_no_identifier_name_or_address_reaches_the_logs(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        run(clean_readings())
        run(replaced(clean_readings(), "premises_proof", holder_name="Sharma Traders", address="Plot 22, Navrangpura"))

    for secret in ("AAAFS1234K", "24AAAFS1234K1ZH", "Sharma", "SHARMA", "Ring Road", "Navrangpura"):
        assert secret not in caplog.text


def test_the_bands_can_be_set_from_the_environment() -> None:
    settings = Settings.from_env({"VERIFICATION_NAME_VERIFIED": "0.99", "VERIFICATION_ADDRESS_REVIEW": "0.5"})

    assert (settings.name_verified, settings.name_review, settings.address_verified, settings.address_review) == (0.99, 0.70, 0.90, 0.5)
