"""The upload service: what the website calls. Tested against an in-memory store, with the stand-in model."""

import json
from datetime import date
from dataclasses import dataclass, field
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
from checker.verification import InMemoryRegistry, RegistryRecord, VerificationResult
from checker.verification.model import FlagProposal, FlagRequest, FlagResponse, VerificationModel
from tests import factory, packs
from tests.packs import LabelledLineModel

PEOPLE = ({"name": "Asha Sharma", "role": "partner"}, {"name": "Ravi Sharma", "role": "partner"})


@dataclass
class FakeStore:
    case: Case = field(default_factory=lambda: Case("case-1", "partnership", "Sharma Traders", PEOPLE, (), 1))
    files: dict[str, bytes] = field(default_factory=dict)
    uploads: list[StoredUpload] = field(default_factory=list)
    records: list[tuple[int, dict[str, object], bool]] = field(default_factory=list)
    verifications: list[tuple[int, date, VerificationResult]] = field(default_factory=list)
    attempts: list[int] = field(default_factory=list)
    recent: int = 0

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

    def save_verification(self, case: Case, result: VerificationResult) -> int:
        self.attempts.append(1 + sum(1 for run, _, _ in self.verifications if run == case.run))
        self.verifications.append((case.run, result.as_of, result))
        return self.attempts[-1]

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
