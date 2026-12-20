"""The headline case: a generated Sharma Traders partnership pack, read file by file, then assembled."""

from checker.intake import Declared, IntakeError, Pack, Person, assemble
from tests import packs
from checker.intake.demo_reader import LabelledLineModel


def sharma_declared() -> Declared:
    return Declared("partnership", "Sharma Traders", (Person("Asha Sharma", "partner"), Person("Ravi Sharma", "partner")))


def test_a_clean_sharma_traders_pack_is_sorted_read_and_complete() -> None:
    pack = Pack(model=LabelledLineModel())

    outcomes = {slot: pack.upload(file, slot) for slot, file in packs.sharma_pack().items()}

    assert {o.status for o in outcomes.values()} == {"added"}
    record = assemble(sharma_declared(), pack.readings())
    assert record.complete is True
    assert record.flags == () and record.conflicts == ()


def test_the_generated_faults_each_give_the_right_reason() -> None:
    pack = Pack(model=LabelledLineModel())

    codes = {name: o.error.code if o.error else o.status for name, (slot, file) in packs.faults().items()
             for o in [pack.upload(file, slot)]}

    assert codes == {
        "wrong-document": "WRONG_DOCUMENT",
        "unsupported-format": "FORMAT_UNSUPPORTED",
        "too-large": "FILE_TOO_LARGE",
        "too-many-pages": "TOO_MANY_PAGES",
        "locked": "FILE_CORRUPT_OR_LOCKED",
        "blank-scan": "FILE_UNREADABLE",
    }


def test_a_pack_missing_the_premises_proof_is_not_complete() -> None:
    pack = Pack(model=LabelledLineModel())
    for slot, file in packs.sharma_pack().items():
        if slot != "premises_proof":
            pack.upload(file, slot)

    record = assemble(sharma_declared(), pack.readings())

    assert record.complete is False
    assert [r.id for r in record.requirements if r.status == "missing"] == ["bank:premises_proof"]


def test_a_duplicate_upload_is_a_notice_not_an_error() -> None:
    pack = Pack(model=LabelledLineModel())
    slot, file = next(iter(packs.sharma_pack().items()))
    pack.upload(file, slot)

    again = pack.upload(file, slot)

    assert again.status == "already_uploaded" and not isinstance(again.error, IntakeError)


def test_a_photo_whose_printed_heading_the_ocr_dropped_is_still_classified_from_its_content() -> None:
    import pytest

    pytest.importorskip("rapidocr_onnxruntime")
    from checker.intake import UploadedFile
    from checker.intake.ocr import RapidOcrEngine
    from tests import factory

    photo = UploadedFile("gst.jpg", factory.make_image(packs.lines_for("gst")))
    pack = Pack(model=LabelledLineModel(), ocr=RapidOcrEngine())

    outcome = pack.upload(photo, "gst")

    assert outcome.status == "added" and outcome.reading is not None
    gstin = outcome.reading.field("gstin")
    assert gstin is not None and gstin.value == "24AAAFS1234K1ZH"
    legal = outcome.reading.field("legal_name")
    assert legal is not None and legal.value is not None and legal.value.upper().replace(" ", "") == "SHARMATRADERS"
