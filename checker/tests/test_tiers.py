"""Tiers, at the `tier_of` seam: the worst finding decides, and only code decides."""

from datetime import date
from typing import Any

from checker.intake.models import ApplicationRecord, Conflict, ConflictValue, Flag, Reading
from checker.verification import CheckResult, DownRegistry, VerificationResult, verify
from checker.verification.rules import Rule, RuleSet
from checker.verification.tiers import tier_of

from tests.verification_helpers import ADDRESS, SHARMA, clean_readings, clean_registry, replaced

AS_OF = date(2026, 12, 19)


def tier(readings: list[Reading] | None = None, **kw: Any) -> str:
    result = verify(SHARMA, tuple(readings or clean_readings()), as_of=AS_OF, registry=kw.pop("registry", clean_registry()), sleep=lambda s: None, **kw)
    return tier_of(result).name


def trdrs() -> list[Reading]:
    return replaced(clean_readings(), "gst", gstin="24AAAFS1234K1ZH", legal_name="SHARMA TRDRS", trade_name="Sharma Trdrs", principal_place=ADDRESS)


def test_a_clean_record_is_verified() -> None:
    assert tier() == "verified"


def test_a_difference_that_a_rule_accepted_is_still_verified() -> None:
    rule = Rule("R-1", "abbreviation", "trdrs", "traders", "name", None, "Priya")

    assert tier(trdrs(), rules=RuleSet(1, (rule,))) == "verified"


def test_only_a_name_or_address_that_is_close_but_not_identical_is_low_risk() -> None:
    assert tier(trdrs()) == "low"
    near_address = replaced(clean_readings(), "premises_proof", holder_name="Sharma Traders", address="Shop 9, Ring Road, Srt, Gj 395002")
    assert tier(near_address) == "low"


def test_an_expired_document_is_medium_risk() -> None:
    assert tier(replaced(clean_readings(), "trade_licence", business_name="Sharma Traders", address=ADDRESS, valid_until="30/06/2025")) == "medium"


def test_an_unreachable_register_is_medium_risk() -> None:
    assert tier(registry=DownRegistry(clean_registry(), {"gstin"})) == "medium"


def test_an_intake_conflict_or_an_intake_flag_is_medium_risk() -> None:
    conflict = ApplicationRecord((), True, (), (Conflict("pan", (ConflictValue("entity_pan", "A"), ConflictValue("itr", "B"))),))
    flag = ApplicationRecord((), True, (Flag("TYPE_MISMATCH", "deed", ("partnership_deed",)),), ())

    assert tier(record=conflict) == "medium" and tier(record=flag) == "medium"


def test_a_check_the_model_moved_to_needs_review_is_medium_risk_even_if_it_is_only_a_name() -> None:
    from checker.verification.model import FlagProposal, FlagRequest, FlagResponse

    class Flags:
        def flag(self, request: FlagRequest) -> FlagResponse:
            row = next(r for r in request.rows if "Business name agrees" in r.label)
            return FlagResponse((FlagProposal(row.ref, "Looks odd."),))

    assert tier(model=Flags()) == "medium"


def test_a_mismatch_an_invalid_identifier_or_a_missing_record_is_high_risk() -> None:
    assert tier(replaced(clean_readings(), "gst", gstin="24AAAFS1234K1ZH", legal_name="SHARMA HARDWARE", trade_name="Sharma Hardware", principal_place=ADDRESS)) == "high"
    assert tier(replaced(clean_readings(), "entity_pan", pan="AAAFS1234", entity_name="Sharma Traders")) == "high"
    assert tier(replaced(clean_readings(), "firm_reg", firm_name="Sharma Traders", registration_number="GJ-SRT-2020-9999")) == "high"


def test_two_medium_findings_make_a_case_high_risk() -> None:
    both = replaced(clean_readings(), "trade_licence", business_name="Sharma Traders", address=ADDRESS, valid_until="30/06/2025")

    assert tier(both, registry=DownRegistry(clean_registry(), {"gstin"})) == "high"


def test_the_tier_names_what_drove_it_without_showing_any_value() -> None:
    result = verify(SHARMA, tuple(trdrs()), as_of=AS_OF, registry=clean_registry())

    t = tier_of(result)

    assert t.name == "low" and any("business_name_agrees" in r for r in t.reasons)
    assert "Sharma" not in " ".join(t.reasons).title() and "TRDRS" not in " ".join(t.reasons).upper()


def test_an_empty_result_is_verified_and_not_checked_items_do_not_raise_the_tier() -> None:
    nothing = VerificationResult(AS_OF, (CheckResult("x", "g", "l", "bank", "not_checked", "why"),))

    assert tier_of(nothing).name == "verified"
