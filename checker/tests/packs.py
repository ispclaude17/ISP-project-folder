"""Made-up Sharma Traders documents (PDFs), faults, and a stand-in model that reads this layout. No real data."""

from checker.intake import UploadedFile
from checker.intake.demo_reader import LAYOUT
from tests import factory

ADDRESS = "Shop 9, Ring Road, Surat, Gujarat 395002"
PARTNERS = {
    "Asha Sharma": ("ABCPS1234D", "2345 6789 0123", "05/05/1985"),
    "Ravi Sharma": ("BCDPS2345E", "3456 7890 1234", "12/08/1987"),
}

def lines_for(slot: str) -> list[str]:
    doc, _, person = slot.partition("|")
    values: dict[str, str] = {
        "firm_name": "Sharma Traders", "partner_names": "Asha Sharma; Ravi Sharma", "deed_date": "01/04/2020",
        "address": ADDRESS, "profit_shares": "50:50", "registration_number": "GJ-SRT-2020-0457",
        "registration_date": "15/04/2020", "registrar": "Registrar of Firms, Gujarat",
        "pan": "AAAFS1234K", "entity_name": "Sharma Traders", "formation_date": "01/04/2020",
        "business_name": "Sharma Traders", "business_address": ADDRESS, "phone": "9876543210",
        "email": "asha@sharmatraders.example", "people_listed": "Asha Sharma; Ravi Sharma",
        "gstin": "24AAAFS1234K1ZH", "legal_name": "SHARMA TRADERS", "trade_name": "Sharma Traders",
        "principal_place": ADDRESS, "constitution": "Partnership", "holder_name": "Sharma Traders",
        "document_date": "10/12/2026", "letter_date": "02/01/2026", "signatory_names": "Asha Sharma; Ravi Sharma",
        "licence_number": "SRT/TL/2021/889", "issue_date": "01/07/2021", "valid_until": "30/06/2027",
        "issuing_authority": "Surat Municipal Corporation",
    }
    if person:
        pan, aadhaar, dob = PARTNERS[person]
        values.update({"person_name": person, "pan": pan, "aadhaar_last4": aadhaar, "date_of_birth": dob,
                       "father_name": "Mahesh Sharma", "address": "4 Park Road, Surat 395001"})
        if doc == "person_pan":
            values["person_name"] = person
    title, fields = LAYOUT[doc]
    return [title] + [f"{label}: {values[key]}" for key, label in fields]


def pdf_for(slot: str) -> UploadedFile:
    name = slot.replace("|", "-").replace(" ", "_").lower() + ".pdf"
    return UploadedFile(name, factory.make_pdf([lines_for(slot)]))


def sharma_pack() -> dict[str, UploadedFile]:
    slots = ["partnership_deed", "firm_reg", "entity_pan", "application_form", "gst", "premises_proof", "authority_letter"]
    for person in PARTNERS:
        slots += [f"identity_doc|{person}", f"person_pan|{person}"]
    return {slot: pdf_for(slot) for slot in slots}


def faults() -> dict[str, tuple[str, UploadedFile]]:
    return {
        "wrong-document": ("gst", pdf_for("trade_licence")),
        "unsupported-format": ("gst", UploadedFile("gst.heic", b"\x00\x00\x00\x18ftypheic" + bytes(100))),
        "too-large": ("gst", UploadedFile("gst.pdf", b"%PDF-1.4" + bytes(11 * 1024 * 1024))),
        "too-many-pages": ("gst", UploadedFile("gst.pdf", factory.make_pdf([lines_for("gst")] * 21))),
        "locked": ("gst", UploadedFile("gst.pdf", factory.lock(pdf_for("gst").content))),
        "blank-scan": ("gst", UploadedFile("gst.png", factory.make_image([""], "PNG"))),
    }
