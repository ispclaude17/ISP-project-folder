"""Verification at its main seam: verify(declared, readings, as_of, registry) -> VerificationResult."""

import logging
from datetime import date

import pytest

from checker.intake.models import ApplicationRecord, Conflict, ConflictValue, Flag, Reading, RequirementResult
from checker.intake.model import DailyCapReached
from checker.verification.model import FlagProposal, FlagRequest, FlagResponse
from checker.verification import InMemoryRegistry, Registry, RegistryRecord, Settings, SourceUnavailable, VerificationResult, verify

from tests.verification_helpers import ADDRESS, SHARMA, clean_readings, clean_registry, reading, replaced, without

AS_OF = date(2026, 12, 19)


def run(readings: list[Reading], registry: Registry | None = None, settings: Settings | None = None) -> VerificationResult:
    return verify(SHARMA, tuple(readings), as_of=AS_OF, registry=registry or clean_registry(), settings=settings or Settings())


def status_of(result: VerificationResult, check_id: str) -> str:
    return next(c for c in result.checks if c.id == check_id).status


def test_a_clean_record_verifies_every_check_and_each_has_a_citation() -> None:
    result = run(clean_readings())

    assert result.as_of == AS_OF
    assert {c.status for c in result.checks} <= {"verified", "not_checked"}  # optional documents (Udyam, shop licence) are absent
    assert all(c.status == "verified" for c in result.checks if c.values)  # every check that had data is verified
    assert all(c.citations for c in result.checks if c.values)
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
    near = run(replaced(clean_readings(), "premises_proof", holder_name="Sharma Traders", address="Shop 9, Ring Rd, Surat, Gujarat 395002"))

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


# ---- ticket 02: structural checks, expiry, patterns, people ----

def test_the_gstin_must_contain_the_pan_of_the_business() -> None:
    other = replaced(clean_readings(), "entity_pan", pan="AAAFS9999Z", entity_name="Sharma Traders")

    assert status_of(run(clean_readings()), "gstin_contains_pan") == "verified"
    assert status_of(run(other), "gstin_contains_pan") == "mismatch"
    assert status_of(run(without(clean_readings(), "entity_pan")), "gstin_contains_pan") == "not_checked"


def test_the_gstin_state_must_match_the_state_in_the_address() -> None:
    wrong = replaced(clean_readings(), "application_form", business_name="Sharma Traders", business_address="Shop 9, Ring Road, Surat, Maharashtra 395002")
    plain = "Shop 9, Ring Road, Surat 395002"
    silent = [reading("gst", gstin="24AAAFS1234K1ZH", legal_name="SHARMA TRADERS", principal_place=plain),
              reading("application_form", business_name="Sharma Traders", business_address=plain)]

    assert status_of(run(clean_readings()), "gstin_state_matches_address") == "verified"
    assert status_of(run(wrong), "gstin_state_matches_address") == "mismatch"
    assert status_of(run(silent), "gstin_state_matches_address") == "not_checked"  # no state named in any address


@pytest.mark.parametrize(
    ("business_type", "pan", "expected"),
    [("partnership", "AAAFS1234K", "verified"), ("partnership", "AAACS1234K", "mismatch"), ("private_limited", "AAACS1234K", "verified"),
     ("proprietorship", "AAAPS1234K", "verified"), ("proprietorship", "AAAFS1234K", "mismatch")],
)
def test_the_pan_holder_letter_must_fit_the_declared_business_type(business_type: str, pan: str, expected: str) -> None:
    declared = SHARMA.__class__(business_type, "Sharma Traders", SHARMA.people)
    readings = replaced(clean_readings(), "entity_pan", pan=pan, entity_name="Sharma Traders")

    result = verify(declared, tuple(readings), as_of=AS_OF, registry=clean_registry())

    check = next(c for c in result.checks if c.id == "pan_holder_type")
    assert check.status == expected and check.partly_confirmed


def test_an_expired_licence_is_expired_and_a_future_one_is_verified() -> None:
    expired = replaced(clean_readings(), "trade_licence", business_name="Sharma Traders", address=ADDRESS, valid_until="31/03/2026")
    unreadable = replaced(clean_readings(), "trade_licence", business_name="Sharma Traders", address=ADDRESS, valid_until="end of next year")
    today = replaced(clean_readings(), "trade_licence", business_name="Sharma Traders", address=ADDRESS, valid_until="19/12/2026")

    assert status_of(run(clean_readings()), "trade_licence_valid") == "verified"
    assert status_of(run(expired), "trade_licence_valid") == "expired"
    assert status_of(run(today), "trade_licence_valid") == "verified"  # valid on the as-of date itself
    assert status_of(run(unreadable), "trade_licence_valid") == "needs_review"  # never a pass
    assert status_of(run(without(clean_readings(), "trade_licence")), "trade_licence_valid") == "not_checked"


def test_an_identity_document_past_its_expiry_date_is_expired_for_that_person() -> None:
    readings = [r for r in clean_readings() if not (r.document_type == "identity_doc" and r.person == "Ravi Sharma")]
    readings.append(reading("identity_doc", "Ravi Sharma", person_name="Ravi Sharma", expiry_date="01/01/2026"))

    result = run(readings)

    assert status_of(result, "identity_expiry:Ravi Sharma") == "expired"
    assert status_of(result, "identity_expiry:Asha Sharma") == "verified"


@pytest.mark.parametrize(
    ("doc", "field", "value", "check", "expected"),
    [
        ("udyam", "udyam_number", "UDYAM-GJ-01-1234567", "udyam_format", "verified"),
        ("udyam", "udyam_number", "UDYAM-GJ-01-123456", "udyam_format", "invalid"),
        ("cert_inc", "incorporation_number", "U12345GJ2020PTC123456", "cin_format", "verified"),
        ("cert_inc", "incorporation_number", "X12345GJ2020PTC123456", "cin_format", "invalid"),
    ],
)
def test_udyam_and_cin_are_checked_for_pattern_only(doc: str, field: str, value: str, check: str, expected: str) -> None:
    other = {"udyam": {"enterprise_name": "Sharma Traders"}, "cert_inc": {"entity_name": "Sharma Traders"}}[doc]
    declared = SHARMA.__class__("private_limited" if doc == "cert_inc" else "partnership", "Sharma Traders", SHARMA.people)
    readings = tuple(replaced(clean_readings(), doc, **{field: value}, **other))

    result = verify(declared, readings, as_of=AS_OF, registry=clean_registry())

    assert status_of(result, check) == expected


def test_the_registration_record_is_looked_up_like_the_other_registers() -> None:
    result = run(clean_readings())
    gone = run(clean_readings(), registry=InMemoryRegistry([]))

    assert status_of(result, "registration_registry") == "verified"
    assert status_of(gone, "registration_registry") == "mismatch"


def test_declared_people_and_identity_documents_must_agree() -> None:
    swapped = replaced(clean_readings(), "partnership_deed", firm_name="Sharma Traders", address=ADDRESS, partner_names="Asha Sharma; Dinesh Patel")
    bad_id = [r for r in clean_readings() if not (r.document_type == "identity_doc" and r.person == "Asha Sharma")]
    bad_id.append(reading("identity_doc", "Asha Sharma", person_name="Kiran Mehta", expiry_date="01/01/2035"))

    assert status_of(run(clean_readings()), "declared_people_agree") == "verified"
    assert status_of(run(swapped), "declared_people_agree") == "mismatch"  # Ravi Sharma is not in the deed
    assert status_of(run(bad_id), "person_name_agrees:Asha Sharma") == "mismatch"
    assert status_of(run(clean_readings()), "person_name_agrees:Asha Sharma") == "verified"


def test_checks_that_do_not_exist_for_a_business_type_are_not_built() -> None:
    private = SHARMA.__class__("private_limited", "Sharma Traders", SHARMA.people)

    partnership_ids = {c.id for c in run(clean_readings()).checks}
    private_ids = {c.id for c in verify(private, tuple(clean_readings()), as_of=AS_OF, registry=clean_registry()).checks}

    assert "cin_format" not in partnership_ids and "cin_format" in private_ids


def test_a_list_that_intake_stored_as_one_field_per_person_is_read_in_full() -> None:
    from checker.intake.models import Field, Reading

    deed = Reading("partnership_deed", "deed.pdf", fields=(
        Field("firm_name", "Sharma Traders", 1, "q", "code"), Field("partner_names", "Asha Sharma", 1, "q", "model-quoted"),
        Field("partner_names", "Ravi Sharma", 1, "q", "model-quoted")), file_hash="d")

    result = run([r for r in clean_readings() if r.document_type != "partnership_deed"] + [deed])

    assert status_of(result, "declared_people_agree") == "verified"


# ---- ticket 02: retries, an unavailable source, the demo switch ----

class Flaky(InMemoryRegistry):
    """Fails the first `fail_times` look-ups of every key, then answers."""

    def __init__(self, records: list[RegistryRecord], fail_times: int) -> None:
        super().__init__(records)
        self.fail_times, self.calls = fail_times, 0

    def lookup(self, source: str, key: str) -> RegistryRecord | None:
        self.calls += 1
        if self.calls <= self.fail_times:
            raise SourceUnavailable
        return super().lookup(source, key)


def only(readings: list[Reading], doc: str) -> list[Reading]:
    return [r for r in readings if r.document_type == doc]


def test_a_source_that_recovers_within_two_retries_still_verifies_and_the_retries_are_recorded() -> None:
    registry = Flaky(list(clean_registry()._records.values()), fail_times=2)
    sleeps: list[float] = []

    result = verify(SHARMA, tuple(only(clean_readings(), "entity_pan")), as_of=AS_OF, registry=registry, sleep=sleeps.append)

    check = next(c for c in result.checks if c.id == "pan_registry")
    assert check.status == "verified" and check.retries == 2 and len(sleeps) == 2


def test_a_source_that_stays_down_after_two_retries_is_source_unavailable_and_nothing_else_changes() -> None:
    registry = Flaky(list(clean_registry()._records.values()), fail_times=3)

    result = verify(SHARMA, tuple(only(clean_readings(), "entity_pan")), as_of=AS_OF, registry=registry, sleep=lambda s: None)

    check = next(c for c in result.checks if c.id == "pan_registry")
    assert check.status == "source_unavailable" and check.retries == 2 and registry.calls == 3
    assert check.citations and "could not be reached" in check.why
    assert status_of(result, "pan_format") == "verified"


def test_a_record_that_is_simply_not_there_is_not_retried() -> None:
    class Counting(InMemoryRegistry):
        calls = 0

        def lookup(self, source: str, key: str) -> RegistryRecord | None:
            Counting.calls += 1
            return None

    verify(SHARMA, tuple(only(clean_readings(), "entity_pan")), as_of=AS_OF, registry=Counting([]), sleep=lambda s: None)

    assert Counting.calls == 1


def test_the_demo_switch_takes_one_source_down_and_leaves_the_others_up() -> None:
    from checker.verification import DownRegistry

    registry = DownRegistry(clean_registry(), down={"pan"})

    result = verify(SHARMA, tuple(clean_readings()), as_of=AS_OF, registry=registry, sleep=lambda s: None)

    assert status_of(result, "pan_registry") == "source_unavailable"
    assert status_of(result, "person_pan_registry:Asha Sharma") == "source_unavailable"
    assert status_of(result, "gstin_registry") == "verified"


# ---- ticket 02: what Intake hands over (conflicts, flags, declared not applicable) ----

def _record(
    requirements: tuple[RequirementResult, ...] = (), flags: tuple[Flag, ...] = (), conflicts: tuple[Conflict, ...] = ()
) -> ApplicationRecord:
    return ApplicationRecord(requirements=requirements, complete=True, flags=flags, conflicts=conflicts)


def test_an_intake_conflict_becomes_a_check_that_needs_review_and_shows_both_values() -> None:
    record = _record(conflicts=(Conflict("pan", (ConflictValue("entity_pan", "AAAFS1234K"), ConflictValue("itr", "AAAFS1234L"))),))

    result = verify(SHARMA, tuple(clean_readings()), as_of=AS_OF, registry=clean_registry(), record=record)

    check = next(c for c in result.checks if c.id == "intake_conflict:pan")
    assert check.status == "needs_review" and check.values == {"entity_pan": "AAAFS1234K", "itr": "AAAFS1234L"}
    assert {c.source for c in check.citations} == {"entity_pan", "itr"}


def test_intake_flags_pass_through_to_the_result_unchanged() -> None:
    flags = (Flag("TYPE_MISMATCH", "partnership_deed", ("partnership_deed",)), Flag("PERSON_NOT_LISTED", "Dinesh Patel", ("partnership_deed",)))

    result = verify(SHARMA, tuple(clean_readings()), as_of=AS_OF, registry=clean_registry(), record=_record(flags=flags))

    assert result.flags == flags


def test_a_document_declared_not_applicable_is_not_checked_and_says_why_never_a_pass() -> None:
    record = _record(requirements=(RequirementResult("bank:gst", "GST certificate", "bank", "not_applicable", "BELOW_GST_THRESHOLD"),))
    readings = without(clean_readings(), "gst")

    result = verify(SHARMA, tuple(readings), as_of=AS_OF, registry=clean_registry(), record=record)

    for check_id in ("gstin_valid", "gstin_registry"):
        check = next(c for c in result.checks if c.id == check_id)
        assert check.status == "not_checked" and "BELOW_GST_THRESHOLD" in check.why


def test_without_a_record_nothing_is_added() -> None:
    result = run(clean_readings())

    assert result.flags == () and not [c for c in result.checks if c.id.startswith("intake_conflict")]


# ---- ticket 02: the model flag and its limits ----

class Scripted:
    """A stand-in model: records what it was shown and answers with what the test gives it."""

    def __init__(self, answer: FlagResponse | None = None, error: Exception | None = None) -> None:
        self.answer, self.error = answer or FlagResponse(()), error
        self.seen: list[FlagRequest] = []

    def flag(self, request: FlagRequest) -> FlagResponse:
        self.seen.append(request)
        if self.error:
            raise self.error
        return self.answer


def flagged(*refs_and_reasons: tuple[str, str]) -> FlagResponse:
    return FlagResponse(tuple(FlagProposal(r, why) for r, why in refs_and_reasons))


def ref_of(model: Scripted, label_part: str) -> str:
    return next(row.ref for row in model.seen[0].rows if label_part in row.label)


def with_model(model: Scripted, readings: list[Reading] | None = None) -> VerificationResult:
    return verify(SHARMA, tuple(readings or clean_readings()), as_of=AS_OF, registry=clean_registry(), model=model, sleep=lambda s: None)


def test_a_model_flag_moves_a_verified_check_to_needs_review_with_its_reason() -> None:
    probe = Scripted(flagged())
    with_model(probe)
    model = Scripted(flagged((ref_of(probe, "Address agrees"), "Reads as a residential address for a trading firm.")))

    result = with_model(model)

    check = next(c for c in result.checks if c.id == "address_agrees")
    assert check.status == "needs_review" and check.model_flag == "Reads as a residential address for a trading firm."
    assert result.model_step == "done"
    assert status_of(result, "pan_format") == "verified"


def test_a_model_can_never_change_a_check_that_is_not_verified() -> None:
    readings = replaced(clean_readings(), "premises_proof", holder_name="Sharma Traders", address="Plot 22, Navrangpura, Ahmedabad 380009")
    probe = Scripted(flagged())
    plain = with_model(probe, readings)
    failed_id = next(c.id for c in plain.checks if c.status == "mismatch")
    guess = "c" + str([c.id for c in plain.checks].index(failed_id) + 1)  # a model guessing the ref of a failed check

    result = with_model(Scripted(flagged((guess, "make it pass"), ("c999", "no such check"))), readings)

    assert status_of(result, failed_id) == "mismatch"
    assert [c.status for c in result.checks] == [c.status for c in plain.checks]


def test_the_model_response_has_no_way_to_say_verified() -> None:
    assert [f for f in FlagProposal.__dataclass_fields__] == ["ref", "reason"]  # a ref and a reason, nothing else


def test_the_model_sees_tokens_labels_and_similarity_never_a_value() -> None:
    model = Scripted(flagged())

    with_model(model)

    shown = repr(model.seen[0])
    for secret in ("AAAFS1234K", "24AAAFS1234K1ZH", "Sharma", "SHARMA", "Ring Road", "Gujarat", "ABCPS1234D", "GJ-SRT-2020-0457"):
        assert secret not in shown
    assert any(row.similarity is not None for row in model.seen[0].rows)
    assert all(row.label and not any(n in row.label for n in ("Asha", "Ravi")) for row in model.seen[0].rows)  # no person in a label


def test_only_checks_that_code_verified_are_shown_to_the_model() -> None:
    readings = replaced(clean_readings(), "premises_proof", holder_name="Sharma Traders", address="Plot 22, Navrangpura, Ahmedabad 380009")
    model = Scripted(flagged())

    result = with_model(model, readings)

    assert len(model.seen[0].rows) == sum(1 for c in result.checks if c.status == "verified")


@pytest.mark.parametrize(
    ("error", "code"),
    [(RuntimeError("boom"), "MODEL_ERROR"), (TimeoutError(), "MODEL_TIMEOUT"), (DailyCapReached("cap"), "DAILY_CAP")],
)
def test_a_model_that_fails_never_blocks_the_run(error: Exception, code: str) -> None:
    plain = run(clean_readings())

    result = with_model(Scripted(error=error))

    assert result.model_step == f"skipped: {code}"
    assert [c.status for c in result.checks] == [c.status for c in plain.checks]


def test_a_refusal_is_recorded_and_the_run_completes() -> None:
    from checker.verification.model import ModelRefused

    result = with_model(Scripted(error=ModelRefused("no")))

    assert result.model_step == "skipped: MODEL_REFUSED" and {c.status for c in result.checks} <= {"verified", "not_checked"}


def test_a_request_over_the_token_budget_is_not_sent() -> None:
    model = Scripted(flagged())

    result = verify(SHARMA, tuple(clean_readings()), as_of=AS_OF, registry=clean_registry(), model=model, settings=Settings(model_token_budget=10))

    assert model.seen == [] and result.model_step == "skipped: MODEL_BUDGET"


def test_a_flag_reason_is_trimmed_and_cleaned() -> None:
    probe = Scripted(flagged())
    with_model(probe)
    model = Scripted(flagged((ref_of(probe, "Address agrees"), "x\n" * 300)))

    result = with_model(model)

    reason = next(c for c in result.checks if c.id == "address_agrees").model_flag
    assert reason is not None and len(reason) <= 200 and "\n" not in reason


def test_without_a_model_the_step_is_not_run() -> None:
    assert run(clean_readings()).model_step == "not_run"


@pytest.mark.parametrize(
    ("address", "expected"),
    [("Shop 90, Ring Road, Surat, Gujarat 395002", "mismatch"),
     ("Shop 9, Ring Road, Surat, Gujarat 395007", "mismatch"),
     ("Ring Road, Surat, Gujarat 395002", "needs_review"),  # a number left out is not a different number
     ("Shop 9, Ring Road, Surat, Gujarat 395 002", "verified")],
)
def test_a_different_shop_number_or_pin_code_is_a_mismatch(address: str, expected: str) -> None:
    result = run(replaced(clean_readings(), "premises_proof", holder_name="Sharma Traders", address=address))

    assert status_of(result, "address_agrees") == expected
