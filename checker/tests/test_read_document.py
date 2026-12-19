"""Behaviour of Intake's `read_document`, tested only through its public interface."""

import logging

import pytest

from checker.intake import Field, IntakeError, ModelResponse, Reading, TextProposal, UploadedFile, read_document
from tests import factory
from tests.stand_ins import Scripted, ScriptedOcr

LONG_ENOUGH = [
    "GOODS AND SERVICES TAX REGISTRATION CERTIFICATE",
    "Legal name of the business is shown below on this page",
    "Principal place of business is shown below on this page",
]


class NeverCalledModel:
    def read(self, request: object) -> object:
        raise AssertionError("the model must not be called for a file that cannot be used")


def read(name: str, content: bytes, slot: str = "gst") -> Reading | IntakeError:
    return read_document(UploadedFile(name, content), slot, model=NeverCalledModel())  # type: ignore[arg-type]


def test_an_unsupported_format_is_refused_and_the_message_lists_the_supported_formats() -> None:
    result = read("gst.heic", b"\x00\x00\x00\x18ftypheic" + bytes(100))

    assert isinstance(result, IntakeError)
    assert (result.code, result.slot, result.error_class) == ("FORMAT_UNSUPPORTED", "gst", "wrong_or_unsupported_file")
    assert "PDF, JPG, PNG" in result.message


def test_a_file_over_ten_megabytes_is_refused() -> None:
    result = read("gst.pdf", b"%PDF-1.4" + bytes(10 * 1024 * 1024 + 1))

    assert isinstance(result, IntakeError) and result.code == "FILE_TOO_LARGE"


def test_a_pdf_over_twenty_pages_is_refused() -> None:
    result = read("gst.pdf", factory.make_pdf([LONG_ENOUGH] * 21))

    assert isinstance(result, IntakeError) and result.code == "TOO_MANY_PAGES"


def test_a_file_that_claims_to_be_a_pdf_but_is_not_is_corrupt() -> None:
    result = read("gst.pdf", b"this is not a pdf at all")

    assert isinstance(result, IntakeError) and result.code == "FILE_CORRUPT_OR_LOCKED"


def test_a_password_protected_pdf_is_refused() -> None:
    result = read("gst.pdf", factory.lock(factory.make_pdf([LONG_ENOUGH])))

    assert isinstance(result, IntakeError) and result.code == "FILE_CORRUPT_OR_LOCKED"


def test_a_pdf_with_no_readable_text_and_no_ocr_is_unreadable() -> None:
    result = read("gst.pdf", factory.make_pdf([["x"]]))

    assert isinstance(result, IntakeError) and result.code == "FILE_UNREADABLE"
    assert result.page == 1


GST_LINES = [
    "GOODS AND SERVICES TAX REGISTRATION CERTIFICATE",
    "Registration Number: 24ABCDE1234F1Z5",
    "Legal name: SHARMA TRADERS",
    "Trade name: Sharma Traders",
    "Principal place of business: Shop 9, Ring Road, Surat",
    "Date of registration: 01/04/2022",
    "Constitution of business: Partnership",
]


def gst_answer(**overrides: object) -> ModelResponse:
    fields = {
        "legal_name": ("Legal name: SHARMA TRADERS", "SHARMA TRADERS"),
        "trade_name": ("Trade name: Sharma Traders", "Sharma Traders"),
        "principal_place": ("Principal place of business: Shop 9, Ring Road, Surat", "Shop 9, Ring Road, Surat"),
        "constitution": ("Constitution of business: Partnership", "Partnership"),
    }
    return ModelResponse(
        document_type=str(overrides.get("document_type", "gst")),
        token_assignments={},
        text_fields=tuple(TextProposal(k, v, 1, q) for k, (q, v) in fields.items()),
    )


def read_gst(model: Scripted, lines: list[str] | None = None) -> Reading | IntakeError:
    pdf = factory.make_pdf([lines or GST_LINES])
    return read_document(UploadedFile("gst.pdf", pdf), "gst", model=model)


def as_reading(result: Reading | IntakeError) -> Reading:
    assert isinstance(result, Reading), result
    return result


def test_a_gst_certificate_is_classified_and_its_fields_read_with_their_source() -> None:
    reading = as_reading(read_gst(Scripted(gst_answer())))

    assert (reading.document_type, reading.classified_by, reading.business_name) == ("gst", "model", "SHARMA TRADERS")
    gstin = reading.field("gstin")
    assert gstin and (gstin.value, gstin.page, gstin.method) == ("24ABCDE1234F1Z5", 1, "code")
    date = reading.field("registration_date")
    assert date and (date.value, date.method) == ("01/04/2022", "code")
    legal = reading.field("legal_name")
    assert legal and (legal.value, legal.page, legal.method) == ("SHARMA TRADERS", 1, "model-quoted")
    assert legal.quote == "Legal name: SHARMA TRADERS"
    assert reading.field("constitution") and reading.field("constitution").value == "Partnership"  # type: ignore[union-attr]


def test_a_file_whose_content_is_a_different_document_is_a_wrong_document() -> None:
    result = read_gst(Scripted(gst_answer(document_type="trade_licence")))

    assert isinstance(result, IntakeError) and (result.code, result.slot) == ("WRONG_DOCUMENT", "gst")


def test_a_file_the_model_cannot_classify_is_a_wrong_document() -> None:
    result = read_gst(Scripted(ModelResponse(document_type=None, token_assignments={}, text_fields=())))

    assert isinstance(result, IntakeError) and result.code == "WRONG_DOCUMENT"


def test_a_value_that_is_not_in_the_document_is_left_empty_however_the_model_dresses_it_up() -> None:
    invented = ModelResponse(
        document_type="gst",
        token_assignments={},
        text_fields=(
            TextProposal("legal_name", "OTHER COMPANY LTD", 1, "Legal name: OTHER COMPANY LTD"),  # quote not in the text
            TextProposal("trade_name", "Totally Different", 1, "Trade name: Sharma Traders"),  # value not in its quote
            TextProposal("principal_place", "Shop 9, Ring Road, Surat", 7, "Principal place of business: Shop 9, Ring Road, Surat"),  # no page 7
            TextProposal("not_a_gst_field", "x", 1, "Legal name: SHARMA TRADERS"),  # unknown field
        ),
    )

    reading = as_reading(read_gst(Scripted(invented)))

    for key in ("legal_name", "trade_name", "principal_place"):
        field = reading.field(key)
        assert field is not None and (field.value, field.quote, field.page, field.method) == (None, None, None, "none")
    assert reading.field("not_a_gst_field") is None
    assert reading.business_name is None


def test_when_the_model_fails_the_document_is_passed_on_with_model_dependent_fields_empty() -> None:
    reading = as_reading(read_gst(Scripted(RuntimeError("model unavailable"))))

    assert reading.classified_by == "label_only"
    legal = reading.field("legal_name")
    assert legal is not None and legal.value is None
    gstin = reading.field("gstin")
    assert gstin is not None and gstin.value == "24ABCDE1234F1Z5"


PRIVATE_FORM = [
    "APPLICATION FOR A BUSINESS ACCOUNT",
    "Business name: Sharma Traders",
    "Business PAN: ABCDE1234F and GSTIN 24ABCDE1234F1Z5",
    "Mobile: 9876543210, email: asha@sharmatraders.example",
    "Company identity number: U12345GJ2020PTC123456",
    "Aadhaar of contact person: 1234 5678 9012",
    "Date of application: 15/12/2026",
]


def test_nothing_identifying_reaches_the_model() -> None:
    model = Scripted(ModelResponse("application_form", {}, ()))

    read_document(UploadedFile("form.pdf", factory.make_pdf([PRIVATE_FORM])), "application_form", model=model)

    (request,) = model.requests
    seen = repr(request)
    for value in ("ABCDE1234F", "24ABCDE1234F1Z5", "9876543210", "asha@sharmatraders.example", "U12345GJ2020PTC123456",
                  "1234 5678 9012", "123456789012", "15/12/2026"):
        assert value not in seen
    assert "Business name: Sharma Traders" in seen  # names and addresses are visible in v1 (ADR 0002)
    assert set(request.token_kinds.values()) >= {"pan", "gstin", "phone", "email", "cin", "aadhaar", "date"}


def test_only_the_last_four_digits_of_an_aadhaar_number_are_kept_anywhere_in_the_reading() -> None:
    lines = ["IDENTITY CARD OF THE HOLDER", "Name: Asha Sharma  Aadhaar number 1234 5678 9012", "Address: 4 Park Road, Surat"]
    token_quote = "Name: Asha Sharma  Aadhaar number [AADHAAR_1]"
    model = Scripted(ModelResponse("identity_doc", {}, (TextProposal("person_name", "Asha Sharma", 1, token_quote),)))

    reading = as_reading(read_document(UploadedFile("id.pdf", factory.make_pdf([lines])), "identity_doc|Asha Sharma", model=model))

    last4 = reading.field("aadhaar_last4")
    assert last4 is not None and (last4.value, last4.quote) == ("9012", "XXXX XXXX 9012")
    name = reading.field("person_name")
    assert name is not None and name.quote is not None and "XXXX XXXX 9012" in name.quote
    assert "1234 5678" not in repr(reading) and "123456789012" not in repr(reading)


def test_when_two_values_of_one_kind_could_fit_a_field_the_model_picks_and_it_is_recorded_as_chosen() -> None:
    lines = ["IDENTITY CARD OF THE HOLDER", "Name: Asha Sharma", "Date of birth: 05/05/1990", "Valid until: 01/01/2030"]
    ask = Scripted(ModelResponse("identity_doc", {}, ()))
    read_document(UploadedFile("id.pdf", factory.make_pdf([lines])), "identity_doc|Asha Sharma", model=ask)
    kinds = ask.requests[0].token_kinds
    dates = [t for t, k in kinds.items() if k == "date"]
    assert len(dates) == 2
    (first, second) = sorted(dates)

    chosen = Scripted(ModelResponse("identity_doc", {"date_of_birth": first, "expiry_date": second}, ()))
    reading = as_reading(read_document(UploadedFile("id.pdf", factory.make_pdf([lines])), "identity_doc|Asha Sharma", model=chosen))
    dob, expiry = reading.field("date_of_birth"), reading.field("expiry_date")
    assert dob is not None and (dob.value, dob.method) == ("05/05/1990", "model-chose")
    assert expiry is not None and (expiry.value, expiry.method) == ("01/01/2030", "model-chose")

    unassigned = as_reading(read_document(UploadedFile("id.pdf", factory.make_pdf([lines])), "identity_doc|Asha Sharma", model=ask))
    assert (unassigned.field("date_of_birth") or Field("x", "bad", 0, None, "x")).value is None

    wrong_kind = Scripted(ModelResponse("identity_doc", {"date_of_birth": "[PAN_9]"}, ()))
    bad = as_reading(read_document(UploadedFile("id.pdf", factory.make_pdf([lines])), "identity_doc|Asha Sharma", model=wrong_kind))
    assert (bad.field("date_of_birth") or Field("x", "bad", 0, None, "x")).value is None


def test_no_document_text_is_written_to_the_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)

    read_gst(Scripted(RuntimeError("model unavailable")))
    read_gst(Scripted(gst_answer()))

    logged = " ".join(r.getMessage() for r in caplog.records)
    for fragment in ("SHARMA", "Sharma", "24ABCDE1234F1Z5", "Surat", "Ring Road"):
        assert fragment not in logged


def test_a_photo_is_read_by_ocr_and_its_fields_are_grounded_in_the_ocr_text() -> None:
    pytest.importorskip("rapidocr_onnxruntime")
    from checker.intake.ocr import RapidOcrEngine

    photo = factory.make_image(GST_LINES)
    result = read_document(UploadedFile("gst.jpg", photo), "gst", model=Scripted(gst_answer()), ocr=RapidOcrEngine())

    reading = as_reading(result)
    gstin = reading.field("gstin")
    assert gstin is not None and (gstin.value, gstin.method) == ("24ABCDE1234F1Z5", "code")
    legal = reading.field("legal_name")
    assert legal is not None and legal.method == "model-quoted" and legal.value is not None
    assert legal.value.replace(" ", "").upper().endswith("SHARMATRADERS")


def test_a_scanned_pdf_with_no_text_layer_is_sent_to_ocr_page_by_page() -> None:
    ocr = ScriptedOcr("\n".join(GST_LINES))

    result = read_document(
        UploadedFile("gst.pdf", factory.make_scanned_pdf(GST_LINES)), "gst", model=Scripted(gst_answer()), ocr=ocr
    )

    assert len(ocr.images) == 1 and ocr.images[0].startswith(b"\x89PNG")
    assert as_reading(result).field("gstin") is not None


def test_a_photo_cannot_be_read_when_no_ocr_engine_is_configured() -> None:
    result = read_document(UploadedFile("gst.jpg", factory.make_image(GST_LINES)), "gst", model=NeverCalledModel())  # type: ignore[arg-type]

    assert isinstance(result, IntakeError) and (result.code, result.page) == ("FILE_UNREADABLE", 1)


def test_a_blank_scan_is_unreadable() -> None:
    result = read_document(
        UploadedFile("gst.png", factory.make_image([""], "PNG")), "gst", model=NeverCalledModel(), ocr=ScriptedOcr("  ")  # type: ignore[arg-type]
    )

    assert isinstance(result, IntakeError) and (result.code, result.page) == ("FILE_UNREADABLE", 1)
