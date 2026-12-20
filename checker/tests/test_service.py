"""The upload service: what the website calls. Tested against an in-memory store, with the stand-in model."""

import json
from datetime import date
from dataclasses import replace, dataclass, field
from typing import Any

import pytest

from checker.intake import IntakeError, Reading, UploadedFile
from checker.intake.serialize import reading_from_dict, reading_to_dict
from checker.intake.service import (
    Case,
    RateLimited,
    ServiceError,
    StoredUpload,
    handle_recheck,
    handle_status,
    handle_submit,
    handle_upload,
)
from checker.verification.decisions import Decision, StoredDecision
from checker.verification.letters import Letter, StoredLetter, Wording
from checker.verification.rules import RuleSet
from checker.verification.tiers import Tier
from checker.verification import InMemoryRegistry, RegistryRecord, VerificationResult
from checker.verification.model import FlagProposal, FlagRequest, FlagResponse, VerificationModel
from tests import factory, packs
from checker.intake.demo_reader import LabelledLineModel

PEOPLE = ({"name": "Asha Sharma", "role": "partner"}, {"name": "Ravi Sharma", "role": "partner"})


@dataclass
class FakeStore:
    case: Case = field(default_factory=lambda: Case("case-1", "partnership", "Sharma Traders", PEOPLE, (), 1, "asha@sharmatraders.example"))
    files: dict[str, bytes] = field(default_factory=dict)
    uploads: list[StoredUpload] = field(default_factory=list)
    records: list[tuple[int, dict[str, object], bool]] = field(default_factory=list)
    verifications: list[tuple[int, date, VerificationResult]] = field(default_factory=list)
    attempts: list[int] = field(default_factory=list)
    tiers: list[str] = field(default_factory=list)
    log: list[StoredDecision] = field(default_factory=list)
    recent: int = 0
    fail_decisions: bool = False
    fail_letters: bool = False
    letters: list[tuple[str, StoredLetter, Letter]] = field(default_factory=list)
    marked: list[tuple[str, str]] = field(default_factory=list)

    def get_case(self, case_id: str) -> Case | None:
        return self.case if case_id == self.case.id else None

    def download(self, path: str) -> bytes:
        return self.files[path]

    def uploads_in_last_hour(self, case_id: str) -> int:
        return self.recent + len(self.uploads)

    def list_uploads(self, case_id: str) -> list[StoredUpload]:
        return list(self.uploads)

    def save_upload(self, case_id: str, upload: StoredUpload) -> None:
        self.uploads.append(upload)

    def handed_over(self, case_id: str, run: int) -> bool:
        return any(r[0] == run and r[2] for r in self.records)

    def save_record(self, case_id: str, run: int, record: dict[str, object]) -> None:
        self.records.append((run, record, True))

    def save_verification(self, case: Case, result: VerificationResult, tier: Tier) -> int:
        self.tiers.append(tier.name)
        self.attempts.append(1 + sum(1 for run, _, _ in self.verifications if run == case.run))
        self.verifications.append((case.run, result.as_of, result))
        return self.attempts[-1]

    def tier_of_run(self, case_id: str, run: int) -> str | None:
        return self.tiers[-1] if self.tiers else None

    def decisions(self, case_id: str) -> list[StoredDecision]:
        return list(self.log)

    def current_run(self, case_id: str) -> int:
        return self.case.run

    def save_decision(self, case_id: str, d: Decision) -> str:
        if self.fail_decisions:
            raise RuntimeError("boom")
        self.log.append(StoredDecision(replace(d, id=f"dec-{len(self.log) + 1}"), "2026-12-20T10:00:00Z"))
        return f"dec-{len(self.log)}"

    def case_contact(self, case_id: str) -> tuple[str, str]:
        return (self.case.business_name, self.case.contact_email)

    def previous_letter(self, case_id: str) -> StoredLetter | None:
        return self.letters[-1][1] if self.letters else None

    def save_letter(self, case_id: str, letter: Letter) -> StoredLetter | None:
        if self.fail_letters:
            raise RuntimeError("boom")
        if any(s.decision_id == letter.decision_id for _, s, _ in self.letters):
            return None
        stored = StoredLetter(f"l{len(self.letters) + 1}", letter.decision_id, letter.run, "2026-12-20T10:00:00+00:00", letter.outcome)
        self.letters.append((case_id, stored, letter))
        return stored

    def mark_letter(self, letter_id: str, status: str, attempts: int = 0, error: str | None = None) -> None:
        self.marked.append((letter_id, status))

    def start_new_run(self, case_id: str, from_run: int) -> None:
        self.case = replace(self.case, run=from_run + 1)

    def put(self, slot: str, file: UploadedFile) -> str:
        path = f"case-1/{slot}/{file.name}"
        self.files[path] = file.content
        return path


TODAY = date(2026, 12, 19)


def sharma_registry() -> InMemoryRegistry:
    return InMemoryRegistry([
        RegistryRecord("pan", "AAAFS1234K", "pan-1", "Sharma Traders"),
        RegistryRecord("pan", "ABCPS1234D", "pan-2", "Asha Sharma"),
        RegistryRecord("pan", "BCDPS2345E", "pan-3", "Ravi Sharma"),
        RegistryRecord("gstin", "24AAAFS1234K1ZH", "gst-1", "SHARMA TRADERS"),
        RegistryRecord("registration", "GJ-SRT-2020-0457", "reg-1", "Sharma Traders"),
    ])


def submit(store: FakeStore, registry: InMemoryRegistry | None = None, model: VerificationModel | None = None) -> dict[str, Any]:
    return handle_submit(store, "case-1", registry or sharma_registry(), lambda: TODAY, model)


def upload(store: FakeStore, slot: str, file: UploadedFile) -> dict[str, Any]:
    return handle_upload(store, LabelledLineModel(), None, "case-1", slot, store.put(slot, file), file.name)


def test_a_good_file_is_read_stored_and_the_missing_list_shrinks() -> None:
    store = FakeStore()

    out = upload(store, "gst", packs.pdf_for("gst"))

    assert out["status"] == "added"
    assert "GST certificate" not in [m["label"] for m in out["missing"]]
    assert any(m["label"] == "Partnership deed" for m in out["missing"])
    assert [u.status for u in store.uploads] == ["added"]


def test_a_bad_file_gives_a_fixed_reason_and_changes_nothing_else() -> None:
    store = FakeStore()
    upload(store, "gst", packs.pdf_for("gst"))

    out = upload(store, "gst", UploadedFile("gst.heic", b"\x00\x00\x00\x18ftypheic" + bytes(60)))

    assert out["status"] == "error"
    assert out["error"] == {"code": "FORMAT_UNSUPPORTED", "message": IntakeError("FORMAT_UNSUPPORTED", "gst").message, "page": None}
    assert [u.status for u in store.uploads] == ["added", "error"]
    assert "GST certificate" not in [m["label"] for m in out["missing"]]


def test_a_second_different_file_replaces_the_first_and_the_same_file_is_a_notice() -> None:
    store = FakeStore()
    first = packs.pdf_for("gst")
    upload(store, "gst", first)
    lines = packs.lines_for("gst")
    lines[3] = "Trade name: Sharma Trading Company"
    changed = UploadedFile("gst2.pdf", factory.make_pdf([lines]))

    assert upload(store, "gst", first)["status"] == "already_uploaded"
    assert upload(store, "gst", changed)["status"] == "replaced"
    assert [u.status for u in store.uploads] == ["added", "already_uploaded", "replaced"]


def test_an_upload_over_the_hourly_limit_is_refused_before_anything_is_read() -> None:
    store = FakeStore(recent=30)

    with pytest.raises(RateLimited):
        upload(store, "gst", packs.pdf_for("gst"))
    assert store.uploads == []


@pytest.mark.parametrize("slot", ["not_a_document", "identity_doc|Nobody Else", "identity_doc"])
def test_a_slot_that_does_not_exist_for_this_case_is_refused(slot: str) -> None:
    with pytest.raises(ServiceError):
        upload(FakeStore(), slot, packs.pdf_for("gst"))


def test_a_case_that_is_not_yours_looks_like_a_case_that_does_not_exist() -> None:
    store = FakeStore()

    with pytest.raises(ServiceError, match="case"):
        handle_upload(store, LabelledLineModel(), None, "someone-elses", "gst", "x", "gst.pdf")


def test_submit_refuses_an_incomplete_pack_and_lists_what_is_missing() -> None:
    store = FakeStore()
    upload(store, "gst", packs.pdf_for("gst"))

    out = submit(store)

    assert out["status"] == "incomplete" and out["code"] == "REQUIREMENT_MISSING"
    assert len(out["missing"]) >= 5
    assert store.records == []


def test_submit_hands_a_complete_pack_over_once_and_the_run_is_then_closed() -> None:
    store = FakeStore()
    for slot, file in packs.sharma_pack().items():
        assert upload(store, slot, file)["status"] == "added"

    out = submit(store)

    assert out["status"] == "handed_over" and out["run"] == 1
    (run, record, handed) = store.records[0]
    assert run == 1 and handed and record["complete"] is True
    assert submit(store)["status"] == "already_handed_over"
    with pytest.raises(ServiceError, match="run"):
        upload(store, "gst", packs.pdf_for("gst"))


def test_what_the_applicant_is_told_never_contains_a_score_or_a_tier() -> None:
    store = FakeStore(case=Case("case-1", "proprietorship", "Sharma Traders", PEOPLE[:1], (), 1))
    out = upload(store, "partnership_deed", packs.pdf_for("partnership_deed"))

    text = json.dumps(out).lower()

    assert not any(w in text for w in ("score", "tier", "confidence", "verified"))
    assert any("partnership" in f["text"].lower() for f in out["flags"])


def test_a_reading_survives_a_round_trip_through_json() -> None:
    pack_reading = LabelledLineModel()
    from checker.intake import Pack

    reading = Pack(model=pack_reading).upload(packs.pdf_for("gst"), "gst").reading
    assert isinstance(reading, Reading)

    assert reading_from_dict(json.loads(json.dumps(reading_to_dict(reading)))) == reading


def test_the_summary_lists_every_requirement_with_its_upload_slots_and_allowed_waivers() -> None:
    out = handle_status(FakeStore(), "case-1")
    by_id = {r["id"]: r for r in out["requirements"]}

    assert by_id["bank:gst"]["slots"] == ["gst"] and by_id["bank:gst"]["needs"] == 1
    assert out["slot_labels"]["gst"] == "GST certificate"
    assert out["slot_labels"]["identity_doc|Asha Sharma"] == "Identity document: Asha Sharma"
    assert "BELOW_GST_THRESHOLD" in {w["code"] for w in by_id["bank:gst"]["waivers"]}
    assert by_id["rbi:entity_pan"]["waivers"] == []
    assert by_id["rbi:identity_doc|Asha Sharma"]["slots"] == ["identity_doc|Asha Sharma"]
    assert [w["code"] for w in by_id["rbi:person_pan|Asha Sharma"]["waivers"]] == ["FORM_60_INSTEAD"]

    proprietor = handle_status(
        FakeStore(case=Case("case-1", "proprietorship", "Kaveri Kirana", PEOPLE[:1], (), 1)), "case-1"
    )
    proof = {r["id"]: r for r in proprietor["requirements"]}["rbi:business_proof"]
    assert proof["needs"] == 2 and len(proof["slots"]) == 7 and "udyam" in proof["slots"]


def test_a_malformed_not_applicable_entry_is_ignored_not_fatal() -> None:
    bad = Case("case-1", "partnership", "Sharma Traders", PEOPLE, ({"x": "1"}, {"requirement_id": 5}), 1)  # type: ignore[dict-item]

    assert handle_status(FakeStore(case=bad), "case-1")["complete"] is False


def test_handing_over_a_complete_pack_runs_verification_once_with_todays_date() -> None:
    store = FakeStore()
    for slot, file in packs.sharma_pack().items():
        upload(store, slot, file)

    submit(store)
    submit(store)  # a second click must not verify again

    assert len(store.verifications) == 1
    run, as_of, result = store.verifications[0]
    assert run == 1 and as_of == TODAY
    assert {c.status for c in result.checks} <= {"verified", "not_checked"}  # no trade licence in this pack


def test_a_verification_that_crashes_does_not_undo_the_hand_over() -> None:
    class Broken(InMemoryRegistry):
        def lookup(self, source: str, key: str) -> RegistryRecord | None:
            raise RuntimeError("boom")

    store = FakeStore()
    for slot, file in packs.sharma_pack().items():
        upload(store, slot, file)

    out = submit(store, Broken([]))

    assert out["status"] == "handed_over" and len(store.records) == 1 and store.verifications == []


def test_an_incomplete_pack_is_not_verified() -> None:
    store = FakeStore()
    upload(store, "gst", packs.pdf_for("gst"))

    submit(store)

    assert store.verifications == []


class FlagsAddress:
    def flag(self, request: FlagRequest) -> FlagResponse:
        ref = next(row.ref for row in request.rows if "Address agrees" in row.label)
        return FlagResponse((FlagProposal(ref, "Please look at the address."),))


def test_the_model_flag_and_intake_flags_travel_with_the_stored_verification() -> None:
    store = FakeStore()
    for slot, file in packs.sharma_pack().items():
        upload(store, slot, file)

    submit(store, model=FlagsAddress())

    result = store.verifications[0][2]
    assert result.model_step == "done"
    assert next(c for c in result.checks if c.id == "address_agrees").model_flag == "Please look at the address."


def test_a_manual_recheck_is_a_new_attempt_kept_beside_the_old_one() -> None:
    store = FakeStore()
    for slot, file in packs.sharma_pack().items():
        upload(store, slot, file)
    submit(store)

    out = handle_recheck(store, "case-1", sharma_registry(), lambda: date(2027, 1, 5))

    assert out == {"status": "rechecked", "run": 1, "attempt": 2}
    assert store.attempts == [1, 2] and [v[1] for v in store.verifications] == [TODAY, date(2027, 1, 5)]


def test_a_recheck_needs_a_run_that_was_handed_over() -> None:
    store = FakeStore()
    upload(store, "gst", packs.pdf_for("gst"))

    with pytest.raises(ServiceError) as caught:
        handle_recheck(store, "case-1", sharma_registry(), lambda: TODAY)
    assert caught.value.http_status == 409


def test_the_rule_set_in_force_is_used_and_its_version_is_stored_with_the_result() -> None:
    from checker.verification.rules import RuleSet

    store = FakeStore()
    for slot, file in packs.sharma_pack().items():
        upload(store, slot, file)

    handle_submit(store, "case-1", sharma_registry(), lambda: TODAY, None, RuleSet(7, ()))

    assert store.verifications[0][2].rule_set_version == 7


def full_pack(store: FakeStore) -> None:
    for slot, file in packs.sharma_pack().items():
        upload(store, slot, file)


def test_handing_over_a_verified_pack_records_its_tier_and_the_agent_approves_it() -> None:
    store = FakeStore()
    full_pack(store)

    submit(store)

    assert store.tiers == ["verified"]
    (stored,) = store.log
    assert (stored.decision.decision, stored.decision.by, stored.decision.auto, stored.decision.run) == ("approve", "Agent", True, 1)


def test_a_medium_risk_pack_waits_for_an_operator_and_the_hand_over_stands() -> None:
    store = FakeStore()
    full_pack(store)
    no_gst_record = InMemoryRegistry([r for r in sharma_registry()._records.values() if r.source != "gstin"])

    out = submit(store, no_gst_record)

    assert out["status"] == "handed_over" and store.tiers[-1] == "high" and store.log == []  # a record not found is high risk


def test_a_failure_while_deciding_never_undoes_the_hand_over(caplog: pytest.LogCaptureFixture) -> None:
    store = FakeStore(fail_decisions=True)
    full_pack(store)

    out = submit(store)

    assert out["status"] == "handed_over" and store.handed_over("case-1", 1) and store.log == []
    assert "DECISION_FAILED RuntimeError" in caplog.text and "Sharma" not in caplog.text


def test_the_applicant_status_shows_the_latest_decision() -> None:
    store = FakeStore()
    full_pack(store)
    submit(store)

    out = handle_status(store, "case-1")

    assert out["decision"] == {"decision": "approve", "reason": "Every check was verified.", "by": "Agent", "auto": True, "run": 1, "at": "2026-12-20T10:00:00Z"}


def test_a_request_for_documents_opens_a_new_run_the_applicant_can_hand_over_again() -> None:
    store = FakeStore()
    full_pack(store)
    store.log.append(StoredDecision(Decision("more", "Priya", False, "medium", "Please send a current licence.", 1), "t"))
    store.case = replace(store.case, run=2)

    assert handle_status(store, "case-1")["status"] == "open" and handle_status(store, "case-1")["run"] == 2
    assert handle_status(store, "case-1")["decision"]["reason"] == "Please send a current licence."


def test_an_application_that_was_approved_or_rejected_cannot_be_handed_over_again() -> None:
    store = FakeStore()
    full_pack(store)
    store.log.append(StoredDecision(Decision("reject", "Priya", False, "high", "Not eligible.", 1), "t"))
    store.case = replace(store.case, run=2)

    with pytest.raises(ServiceError) as caught:
        submit(store)
    assert caught.value.http_status == 409


@pytest.mark.parametrize("email", ["", "no-at-sign", "a@b", "two words@x.test"])
def test_an_application_without_a_valid_contact_email_cannot_be_handed_over(email: str) -> None:
    store = FakeStore()
    full_pack(store)
    store.case = replace(store.case, contact_email=email)

    with pytest.raises(ServiceError, match="email") as caught:
        submit(store)

    assert caught.value.http_status == 400 and not store.handed_over("case-1", 1) and store.verifications == []


def test_the_contact_email_is_never_written_to_the_log(caplog: pytest.LogCaptureFixture) -> None:
    store = FakeStore(fail_decisions=True)
    full_pack(store)

    submit(store)

    assert "sharmatraders.example" not in caplog.text


def test_the_agents_own_decision_creates_one_letter_to_the_contact_email_recorded_in_the_outbox() -> None:
    store = FakeStore()
    full_pack(store)

    submit(store)

    ((case_id, stored, letter),) = store.letters
    assert case_id == "case-1" and letter.to_email == "asha@sharmatraders.example" and letter.outcome == "approve"
    assert letter.decision_id == store.log[0].decision.id and letter.subject == "Your application for Sharma Traders was approved"
    assert store.marked == [(stored.id, "recorded")]


def test_a_case_that_waits_for_an_operator_gets_no_letter_yet() -> None:
    store = FakeStore()
    full_pack(store)
    no_gst = InMemoryRegistry([r for r in sharma_registry()._records.values() if r.source != "gstin"])

    submit(store, no_gst)

    assert store.log == [] and store.letters == []


def test_a_failure_writing_the_letter_never_undoes_the_decision_or_the_hand_over(caplog: pytest.LogCaptureFixture) -> None:
    store = FakeStore(fail_letters=True)
    full_pack(store)

    out = submit(store)

    assert out["status"] == "handed_over" and store.handed_over("case-1", 1) and len(store.log) == 1 and store.letters == []
    assert "LETTER_FAILED RuntimeError" in caplog.text and "sharmatraders.example" not in caplog.text


class FakeWords:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.asked: list[str] = []

    def word(self, outcome: str) -> Wording:
        self.asked.append(outcome)
        if self.error:
            raise self.error
        return Wording("Wonderful news: we are glad to tell you that your application has gone through.", "We look forward to working with you.")


def test_the_agents_letter_is_worded_by_the_model_when_there_is_one_and_the_facts_stay_in_place() -> None:
    store, words = FakeStore(), FakeWords()
    full_pack(store)

    handle_submit(store, "case-1", sharma_registry(), lambda: TODAY, None, RuleSet(), words)

    letter = store.letters[0][2]
    assert words.asked == ["approve"] and letter.wording == "model" and "Wonderful news" in letter.body_text and "Sharma Traders" in letter.body_text


def test_a_failing_model_never_stops_the_letter_or_the_decision() -> None:
    store = FakeStore()
    full_pack(store)

    out = handle_submit(store, "case-1", sharma_registry(), lambda: TODAY, None, RuleSet(), FakeWords(RuntimeError("boom")))

    letter = store.letters[0][2]
    assert out["status"] == "handed_over" and len(store.log) == 1 and letter.wording == "template" and letter.wording_note == "MODEL_ERROR"


def test_after_the_applicant_hands_over_again_the_old_request_for_documents_is_no_longer_shown() -> None:
    store = FakeStore()
    full_pack(store)
    store.log.append(StoredDecision(Decision("more", "Priya", False, "high", "Please send a current licence.", 1, "dec-1"), "t"))
    store.case = replace(store.case, run=2)
    store.records.append((2, {}, True))  # run 2 has been handed over and is not decided yet

    out = handle_status(store, "case-1")

    assert out["status"] == "handed_over" and out["run"] == 2 and "decision" not in out


def test_a_decision_of_the_current_run_is_shown_even_when_it_is_handed_over() -> None:
    store = FakeStore()
    full_pack(store)
    store.case = replace(store.case, run=2)
    store.records.append((2, {}, True))
    store.log.append(StoredDecision(Decision("approve", "Agent", True, "verified", "Every check was verified.", 2, "dec-2"), "t"))

    assert handle_status(store, "case-1")["decision"]["decision"] == "approve"
