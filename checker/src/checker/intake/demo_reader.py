"""A built-in reader for OUR made-up document layout, used when no Anthropic key is set (the demo and the keyless live backend).

It is not a language model. It recognises a document by its printed title line and reads `Label: value` lines. It understands only the
made-up PDFs in `checker/demo/documents`; a real document, a differently laid out one, or a photo whose text does not match will not be
recognised, and Intake will say so. With a key set, the real model reads documents instead.
"""

from checker.intake import FieldSpec, ModelRequest, ModelResponse, TextProposal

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
    "cert_inc": ("CERTIFICATE OF INCORPORATION", [("entity_name", "Name of the company"), ("incorporation_number", "Corporate Identity Number"), ("incorporation_date", "Date of incorporation"), ("registered_office", "Registered office")]),
    "moa": ("MEMORANDUM OF ASSOCIATION", [("entity_name", "Name of the company"), ("director_names", "Subscribers"), ("agreement_date", "Date of memorandum")]),
    "aoa": ("ARTICLES OF ASSOCIATION", [("entity_name", "Name of the company"), ("director_names", "Subscribers"), ("agreement_date", "Date of articles")]),
    "llp_agreement": ("LIMITED LIABILITY PARTNERSHIP AGREEMENT", [("entity_name", "Name of the LLP"), ("director_names", "Designated partners"), ("agreement_date", "Date of agreement")]),
    "resolution": ("BOARD RESOLUTION", [("entity_name", "Name of the company"), ("resolution_date", "Date of resolution"), ("signatory_names", "Authorised signatories")]),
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
