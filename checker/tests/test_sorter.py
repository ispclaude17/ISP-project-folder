"""The sorter: files dropped together, with no label, are placed by what they say they are (ADR 0011)."""

import random
from typing import Any

from checker.intake import IntakeError, ModelResponse, UploadedFile
from checker.intake.read import read_document
from checker.intake.demo_reader import LabelledLineModel
from checker.intake.service import Case, handle_sort
from tests import company_packs, factory, packs
from tests.test_service import FakeStore


def sort(store: FakeStore, file: UploadedFile) -> dict[str, Any]:
    path = f"case-1/dropped/{len(store.files)}-{file.name}"
    store.files[path] = file.content
    return handle_sort(store, LabelledLineModel(), None, "case-1", path, file.name)


def pdf(lines: list[str], name: str = "scan.pdf") -> UploadedFile:
    return UploadedFile(name, factory.make_pdf([lines]))


def test_a_whole_pack_dropped_in_any_order_is_sorted_and_complete() -> None:
    store = FakeStore()
    files = [UploadedFile(f"IMG_{i}.pdf", f.content) for i, f in enumerate(packs.sharma_pack().values())]
    random.Random(7).shuffle(files)

    outcomes = [sort(store, f) for f in files]

    assert {o["outcome"] for o in outcomes} == {"placed"}
    assert outcomes[-1]["complete"] is True and outcomes[-1]["missing"] == []
    assert sorted(u.slot for u in store.uploads) == sorted(packs.sharma_pack())


def test_a_persons_document_goes_to_the_person_named_on_it() -> None:
    out = sort(FakeStore(), pdf(packs.lines_for("person_pan|Ravi Sharma")))

    assert (out["outcome"], out["slot"]) == ("placed", "person_pan|Ravi Sharma")


def test_a_close_but_not_exact_name_is_not_attached_but_suggested() -> None:
    store = FakeStore()
    lines = [line.replace("Asha Sharma", "Asha Sharmaa") for line in packs.lines_for("identity_doc|Asha Sharma")]

    out = sort(store, pdf(lines))

    assert out["outcome"] == "unsorted" and out["document_type"] == "identity_doc"
    assert out["suggested_person"] == "Asha Sharma"
    assert "Asha Sharma" not in [u.slot.partition("|")[2] for u in store.uploads if u.status in ("added", "replaced")]


def test_a_stranger_on_a_personal_document_is_unsorted_without_a_suggestion() -> None:
    lines = [line.replace("Asha Sharma", "Zed Quark") for line in packs.lines_for("identity_doc|Asha Sharma")]

    out = sort(FakeStore(), pdf(lines))

    assert out["outcome"] == "unsorted" and out["suggested_person"] is None


def test_a_document_the_business_type_does_not_need_is_listed_not_needed_and_left_out() -> None:
    store = FakeStore()

    out = sort(store, pdf(company_packs.lines_for(company_packs.JR_ROADLINES, "moa")))

    assert out["outcome"] == "not_needed" and out["document_type"] == "moa"
    assert out["error"] is None and not any(u.status in ("added", "replaced") for u in store.uploads)


def test_a_trade_licence_is_kept_for_a_partnership() -> None:
    out = sort(FakeStore(), pdf(packs.lines_for("trade_licence")))

    assert (out["outcome"], out["slot"]) == ("placed", "trade_licence")


def test_a_file_the_reader_cannot_classify_is_unsorted_not_an_error() -> None:
    out = sort(FakeStore(), pdf(["Holiday photos", "Nothing here that is a bank document at all"]))

    assert out["outcome"] == "unsorted" and out["document_type"] is None and out["error"] is None


def test_file_errors_are_unchanged() -> None:
    out = sort(FakeStore(), UploadedFile("scan.heic", b"\x00\x00\x00\x18ftypheic" + bytes(60)))

    assert out["outcome"] == "error" and out["error"]["code"] == "FORMAT_UNSUPPORTED"


def test_the_same_type_again_replaces_the_earlier_file() -> None:
    store = FakeStore()
    sort(store, pdf(packs.lines_for("gst"), "first.pdf"))
    newer = [*packs.lines_for("gst"), "Reprint"]

    out = sort(store, pdf(newer, "second.pdf"))

    assert (out["outcome"], out["status"]) == ("placed", "replaced")


def test_every_file_seen_counts_towards_the_hourly_limit() -> None:
    store = FakeStore()

    sort(store, pdf(["Holiday photos"]))

    assert len(store.uploads) == 1


# Ticket 02: an unsorted file is placed by hand, through the labelled upload.
def pick(store: FakeStore, slot: str, file: UploadedFile) -> dict[str, Any]:
    from checker.intake.service import handle_upload

    path = f"case-1/{slot}/{file.name}"
    store.files[path] = file.content
    return handle_upload(store, LabelledLineModel(), None, "case-1", slot, path, file.name)


def test_picking_the_suggested_person_places_the_file() -> None:
    store = FakeStore()
    lines = [line.replace("Asha Sharma", "Asha Sharmaa") for line in packs.lines_for("identity_doc|Asha Sharma")]
    assert sort(store, pdf(lines))["outcome"] == "unsorted"

    out = pick(store, "identity_doc|Asha Sharma", pdf(lines))

    assert out["status"] == "added" and out["error"] is None


def test_picking_a_type_the_content_contradicts_is_wrong_document() -> None:
    out = pick(FakeStore(), "person_pan|Asha Sharma", packs.pdf_for("gst"))

    assert out["status"] == "error" and out["error"]["code"] == "WRONG_DOCUMENT"


def test_a_file_the_reader_cannot_classify_cannot_be_forced_into_a_slot() -> None:
    # A blank reading must never satisfy a requirement just because someone labelled it.
    out = pick(FakeStore(), "gst", pdf(["Registration certificate scanned badly", "Legal name: SHARMA TRADERS"]))

    assert out["status"] == "error" and out["error"]["code"] == "WRONG_DOCUMENT"


def test_an_electricity_bill_read_as_a_utility_bill_counts_as_the_address_proof() -> None:
    lines = ["UTILITY BILL", "Holder name: Sharma Traders", f"Address: {packs.ADDRESS}", "Bill date: 10/12/2026"]
    store = FakeStore()
    store.files["case-1/dropped/bill.pdf"] = factory.make_pdf([lines])

    class SaysUtilityBill:
        def read(self, request: Any) -> Any:
            return ModelResponse("utility_bill", {}, ())

    out = handle_sort(store, SaysUtilityBill(), None, "case-1", "case-1/dropped/bill.pdf", "bill.pdf")

    assert (out["outcome"], out["slot"]) == ("placed", "premises_proof")


def test_a_utility_bill_uploaded_as_address_proof_is_accepted() -> None:
    class SaysUtilityBill:
        def read(self, request: Any) -> Any:
            return ModelResponse("utility_bill", {}, ())

    bill = UploadedFile("bill.pdf", factory.make_pdf([["UTILITY BILL", f"Address: {packs.ADDRESS}", "Bill date: 10/12/2026"]]))
    result = read_document(bill, "premises_proof", model=SaysUtilityBill())

    assert not isinstance(result, IntakeError) and result.document_type == "premises_proof"


def test_a_sole_proprietors_dropped_electricity_bill_also_counts_as_address_proof() -> None:
    store = FakeStore(case=Case("case-1", "proprietorship", "Sharma Traders", ({"name": "Asha Sharma", "role": "proprietor"},), (), 1, "asha@sharmatraders.example"))

    class SaysUtilityBill:
        def read(self, request: Any) -> Any:
            return ModelResponse("utility_bill", {}, ())

    store.files["case-1/dropped/bill.pdf"] = factory.make_pdf([["UTILITY BILL", f"Address: {packs.ADDRESS}", "Bill date: 10/12/2026"]])
    out = handle_sort(store, SaysUtilityBill(), None, "case-1", "case-1/dropped/bill.pdf", "bill.pdf")

    assert sorted(u.slot for u in store.uploads) == ["premises_proof", "utility_bill"]
    assert "Business-premises address proof" not in str(out["missing"])
