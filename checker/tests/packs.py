"""Made-up Sharma Traders documents (PDFs), faults, and a stand-in model that reads this layout. No real data."""

from checker.intake import FieldSpec, ModelRequest, ModelResponse, TextProposal, UploadedFile
from tests import factory

ADDRESS = "Shop 9, Ring Road, Surat, Gujarat 395002"
PARTNERS = {
    "Asha Sharma": ("ABCPS1234D", "2345 6789 0123", "05/05/1985"),
    "Ravi Sharma": ("BCDPS2345E", "3456 7890 1234", "12/08/1987"),
}

# document type -> (title line, [(field key, printed label)])
LAYOUT: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "partnership_deed": ("DEED OF PARTNERSHIP", [("firm_name", "Firm name"), ("partner_names", "Partners"), ("deed_date", "Date of deed"), ("address", "Address"), ("profit_shares", "Profit shares")]),
    "firm_reg": ("CERTIFICATE OF REGISTRATION OF FIRM", [("firm_name", "Firm name"), ("registration_number", "Registration number"), ("registration_date", "Date of registration"), ("registrar", "Registrar")]),
    "entity_pan": ("PERMANENT ACCOUNT NUMBER CARD", [("pan", "Permanent Account Number"), ("entity_name", "Name of the entity"), ("formation_date", "Date of formation")]),
    "person_pan": ("PERMANENT ACCOUNT NUMBER CARD", [("pan", "Permanent Account Number"), ("person_name", "Name of the holder"), ("date_of_birth", "Date of birth"), ("father_name", "Father's name")]),
    "application_form": ("APPLICATION FOR A BUSINESS ACCOUNT", [("business_name", "Business name"), ("business_address", "Business address"), ("phone", "Mobile"), ("email", "Email"), ("people_listed", "People")]),
    "gst": ("GOODS AND SERVICES TAX REGISTRATION CERTIFICATE", [("gstin", "Registration number"), ("legal_name", "Legal name"), ("trade_name", "Trade name"), ("principal_place", "Principal place of business"), ("registration_date", "Date of registration"), ("constitution", "Constitution of business")]),
    "premises_proof": ("ELECTRICITY BILL", [("holder_name", "Holder name"), ("address", "Address"), ("document_date", "Bill date")]),
    "authority_letter": ("LETTER OF AUTHORITY OF PARTNERS", [("entity_name", "Entity name"), ("letter_date", "Letter date"), ("signatory_names", "Signatories")]),
    "identity_doc": ("AADHAAR IDENTITY CARD", [("person_name", "Name"), ("aadhaar_last4", "Aadhaar number"), ("date_of_birth", "Date of birth"), ("address", "Address")]),
    "trade_licence": ("TRADE LICENCE", [("business_name", "Business name"), ("licence_number", "Licence number"), ("address", "Address"), ("issue_date", "Issue date"), ("valid_until", "Valid until"), ("issuing_authority", "Issuing authority")]),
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


def _compact(text: str) -> str:
    return "".join(text.split()).lower()


class LabelledLineModel:
    """A stand-in 'model' that reads our made-up layout: titles classify, 'Label: value' lines give fields."""

    def read(self, request: ModelRequest) -> ModelResponse:
        text = [(n, line) for n, page in enumerate(request.pages, start=1) for line in page.splitlines()]
        flat = [_compact(line) for _, line in text]
        best, best_score = None, 0
        for doc, (title, fields) in LAYOUT.items():
            labels = sum(any(f.startswith(_compact(label) + ":") for f in flat) for _, label in fields)
            score = labels + (10 if _compact(title) in flat else 0)
            # OCR can drop the printed heading, so enough matching labels classify a document too.
            if (_compact(title) in flat or labels >= 3) and score > best_score:
                best, best_score = doc, score
        if best is None:
            return ModelResponse(None, {}, ())
        specs = {s.key: s for s in request.fields_by_type[best]}
        assignments: dict[str, str] = {}
        proposals: list[TextProposal] = []
        for key, label in LAYOUT[best][1]:
            spec: FieldSpec | None = specs.get(key)
            found = next(((n, line) for n, line in text if _compact(line).startswith(_compact(label) + ":")), None)
            if spec is None or found is None:
                continue
            page, line = found
            value = line.split(":", 1)[1].strip()
            if spec.kind == "text":
                proposals.append(TextProposal(key, value, page, line))
            elif spec.kind == "text_list":
                proposals += [TextProposal(key, v.strip(), page, line) for v in value.split(";")]
            else:
                token = next((t for t, kind in request.token_kinds.items() if kind == spec.kind and t in line), None)
                if token:
                    assignments[key] = token
        return ModelResponse(best, assignments, tuple(proposals))
