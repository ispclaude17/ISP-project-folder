"""Approved rules applied by code, at the `verify` seam: no model, no lifecycle."""

import logging
from datetime import date

import pytest

from checker.intake.models import ApplicationRecord, Conflict, ConflictValue, Reading
from checker.verification import InMemoryRegistry, RegistryRecord, VerificationResult, verify
from checker.verification.rules import Rule, RuleSet
from checker.verification.tiers import tier_of

from tests.verification_helpers import ADDRESS, SHARMA, clean_readings, clean_registry, replaced

AS_OF = date(2026, 12, 19)
ABBREV = Rule("R-1", "abbreviation", "trdrs", "traders", "name", None, approver="Priya (analyst)")


def trdrs() -> list[Reading]:
    """The GST certificate spells the name 'SHARMA TRDRS': close to the other documents, not identical."""
    return replaced(clean_readings(), "gst", gstin="24AAAFS1234K1ZH", legal_name="SHARMA TRDRS", trade_name="Sharma Trdrs", principal_place=ADDRESS)


def run(readings: list[Reading], rules: RuleSet | None = None, registry: InMemoryRegistry | None = None) -> VerificationResult:
    return verify(SHARMA, tuple(readings), as_of=AS_OF, registry=registry or clean_registry(), rules=rules or RuleSet())


def check(result: VerificationResult, check_id: str):  # type: ignore[no-untyped-def]
    return next(c for c in result.checks if c.id == check_id)


def test_without_a_rule_the_spelling_difference_needs_review() -> None:
    assert check(run(trdrs()), "business_name_agrees").status == "needs_review"


def test_an_approved_rule_turns_the_name_difference_into_verified_under_the_rule_with_its_approver() -> None:
    result = run(trdrs(), RuleSet(3, (ABBREV,)))

    c = check(result, "business_name_agrees")
    assert c.status == "verified" and "Verified under R-1" in c.why
    assert [(a.id, a.approver) for a in c.applied_rules] == [("R-1", "Priya (analyst)")]
    assert result.rule_set_version == 3
    assert check(result, "gstin_registry").status == "verified"  # the register name compare is a name comparison too


def test_a_rule_never_changes_a_mismatch() -> None:
    other = replaced(clean_readings(), "gst", gstin="24AAAFS1234K1ZH", legal_name="SHARMA HARDWARE TRDRS", trade_name="Sharma Hardware Trdrs", principal_place=ADDRESS)

    result = run(other, RuleSet(1, (ABBREV,)))

    assert check(result, "business_name_agrees").status == "mismatch"


def test_a_rule_never_touches_identifiers_dates_or_a_missing_record() -> None:
    readings = replaced(clean_readings(), "entity_pan", pan="AAAFS1234")  # bad shape
    readings = replaced(readings, "trade_licence", valid_until="01/01/2020")
    registry = InMemoryRegistry([r for r in clean_registry()._records.values() if r.source != "registration"])
    rule = Rule("R-9", "abbreviation", "aaafs1234", "aaafs1234k", "either", None, "A")

    result = run(readings, RuleSet(1, (rule,)), registry)

    assert check(result, "pan_format").status == "invalid"
    assert check(result, "trade_licence_valid").status == "expired"
    assert check(result, "registration_registry").status == "mismatch"


def test_a_rule_for_addresses_does_not_apply_to_names_and_a_business_type_scope_is_respected() -> None:
    address_only = Rule("R-2", "abbreviation", "trdrs", "traders", "address", None, "A")
    other_type = Rule("R-3", "abbreviation", "trdrs", "traders", "name", "private_limited", "A")

    assert check(run(trdrs(), RuleSet(1, (address_only,))), "business_name_agrees").status == "needs_review"
    assert check(run(trdrs(), RuleSet(1, (other_type,))), "business_name_agrees").status == "needs_review"  # Sharma is a partnership


def test_a_switched_off_rule_has_no_effect() -> None:
    off = Rule("R-1", "abbreviation", "trdrs", "traders", "name", None, "A", status="off")

    assert check(run(trdrs(), RuleSet(4, (off,))), "business_name_agrees").status == "needs_review"


def test_two_rules_that_disagree_at_run_time_leave_needs_review_citing_both() -> None:
    other = Rule("R-2", "abbreviation", "trdrs", "trades", "name", None, "B")

    c = check(run(trdrs(), RuleSet(5, (ABBREV, other))), "business_name_agrees")

    assert c.status == "needs_review" and "R-1" in c.why and "R-2" in c.why


def test_an_address_rule_verifies_an_address_difference() -> None:
    near = "Shop 9, Ring Road, Srt, Gj 395002"
    readings = replaced(clean_readings(), "premises_proof", address=near)
    rule = Rule("R-4", "spelling_variant", "srt gj", "surat gujarat", "address", None, "A")

    assert check(run(readings), "address_agrees").status == "needs_review"
    c = check(run(readings, RuleSet(2, (rule,))), "address_agrees")
    assert c.status == "verified" and c.applied_rules[0].id == "R-4"


def test_applying_rules_logs_no_names_or_addresses(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)

    run(trdrs(), RuleSet(1, (ABBREV,)))

    text = caplog.text.lower()
    assert "sharma" not in text and "ring road" not in text and "trdrs" not in text


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_a_rule_that_is_not_approved_is_never_applied(status: str) -> None:
    not_live = Rule("R-1", "abbreviation", "trdrs", "traders", "name", None, "A", status=status)

    assert check(run(trdrs(), RuleSet(1, (not_live,))), "business_name_agrees").status == "needs_review"


def test_even_a_rule_that_would_make_two_different_names_equal_cannot_rescue_a_mismatch() -> None:
    other = replaced(clean_readings(), "gst", gstin="24AAAFS1234K1ZH", legal_name="SHARMA HARDWARE", trade_name="Sharma Hardware", principal_place=ADDRESS)
    harmful = Rule("R-8", "spelling_variant", "hardware", "traders", "name", None, "A")

    result = run(other, RuleSet(1, (harmful,)))

    assert check(result, "business_name_agrees").status == "mismatch" and check(result, "gstin_registry").status == "mismatch"


def _name_conflict() -> ApplicationRecord:
    return ApplicationRecord((), True, (), (Conflict("business_name", (
        ConflictValue("gst", "SHARMA TRDRS"), ConflictValue("application_form", "Sharma Traders"))),))


def test_an_intake_name_conflict_that_an_approved_rule_explains_is_verified_under_that_rule() -> None:
    without = verify(SHARMA, tuple(trdrs()), as_of=AS_OF, registry=clean_registry(), record=_name_conflict())
    with_rule = verify(SHARMA, tuple(trdrs()), as_of=AS_OF, registry=clean_registry(), record=_name_conflict(), rules=RuleSet(1, (ABBREV,)))

    assert check(without, "intake_conflict:business_name").status == "needs_review"
    c = check(with_rule, "intake_conflict:business_name")
    assert c.status == "verified" and "Verified under R-1" in c.why and c.applied_rules[0].approver == "Priya (analyst)"
    assert tier_of(with_rule).name == "verified" and tier_of(without).name == "medium"


def test_a_name_conflict_no_rule_explains_stays_for_review_even_when_the_names_are_close() -> None:
    other = Rule("R-2", "abbreviation", "hardware", "traders", "name", None, "A")
    record = ApplicationRecord((), True, (), (Conflict("business_name", (ConflictValue("gst", "SHARMA TRADERS CO"), ConflictValue("application_form", "Sharma Traders"))),))

    result = verify(SHARMA, tuple(clean_readings()), as_of=AS_OF, registry=clean_registry(), record=record, rules=RuleSet(1, (other,)))

    assert check(result, "intake_conflict:business_name").status == "needs_review"


def test_the_models_second_opinion_cannot_undo_an_approved_rule() -> None:
    from checker.verification.model import FlagProposal, FlagRequest, FlagResponse

    class FlagsEverything:
        def flag(self, request: FlagRequest) -> FlagResponse:
            return FlagResponse(tuple(FlagProposal(r.ref, "Looks odd.") for r in request.rows))

    result = verify(SHARMA, tuple(trdrs()), as_of=AS_OF, registry=clean_registry(), model=FlagsEverything(), rules=RuleSet(1, (ABBREV,)))

    by_rule = [c for c in result.checks if c.applied_rules]
    assert by_rule and all(c.status == "verified" and c.model_flag is None for c in by_rule)
    assert any(c.model_flag for c in result.checks)  # it still reviews everything else
