"""Behaviour of a pack: one current file per slot, earlier files kept, results cached by file hash."""

from checker.intake import Pack, UploadedFile
from tests import factory
from tests.stand_ins import Scripted
from tests.test_read_document import GST_LINES, gst_answer

SECOND_VERSION = [*GST_LINES[:-1], "Constitution of business: Partnership firm"]


def gst_file(lines: list[str] | None = None) -> UploadedFile:
    return UploadedFile("gst.pdf", factory.make_pdf([lines or GST_LINES]))


def test_the_first_upload_to_a_slot_is_added_and_available_for_assemble() -> None:
    pack = Pack(model=Scripted(gst_answer()))

    outcome = pack.upload(gst_file(), "gst")

    assert outcome.status == "added" and outcome.reading is not None
    assert [r.document_type for r in pack.readings()] == ["gst"]


def test_an_identical_file_is_a_notice_and_is_not_read_again() -> None:
    model = Scripted(gst_answer())
    pack = Pack(model=model)
    pack.upload(gst_file(), "gst")

    outcome = pack.upload(gst_file(), "gst")

    assert outcome.status == "already_uploaded"
    assert len(model.requests) == 1
    assert pack.history("gst") == ()


def test_a_different_file_replaces_the_current_one_and_the_old_one_stays_in_history() -> None:
    pack = Pack(model=Scripted(gst_answer()))
    first = pack.upload(gst_file(), "gst").reading
    second = pack.upload(gst_file(SECOND_VERSION), "gst")

    assert second.status == "replaced"
    assert pack.readings() == (second.reading,)
    assert pack.history("gst") == (first,)


def test_an_error_never_changes_what_the_slot_already_holds() -> None:
    pack = Pack(model=Scripted(gst_answer()))
    kept = pack.upload(gst_file(), "gst").reading

    refused = pack.upload(UploadedFile("gst.heic", b"\x00\x00\x00\x18ftypheic" + bytes(50)), "gst")

    assert refused.status == "error" and refused.error is not None and refused.error.code == "FORMAT_UNSUPPORTED"
    assert pack.readings() == (kept,)
    assert pack.history("gst") == ()


def test_a_file_seen_before_is_not_sent_to_the_model_again_even_after_it_was_replaced() -> None:
    model = Scripted(gst_answer())
    pack = Pack(model=model)
    pack.upload(gst_file(), "gst")
    pack.upload(gst_file(SECOND_VERSION), "gst")

    back = pack.upload(gst_file(), "gst")

    assert back.status == "replaced"
    assert len(model.requests) == 2
