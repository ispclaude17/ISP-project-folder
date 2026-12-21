"""Made-up private limited company documents (PDFs) for demos and tests. No real data.

JR Roadlines Pvt. Ltd. (directors Jayesh Rajde and Dhiren Rajde): everything agrees, and its records are in the demo registry seed.
Shamson Tradelink Pvt. Ltd. (directors Khush Rajde and Jeet Rajde): none of its records are in the registry, and the documents disagree.
"""

from dataclasses import dataclass, field

from checker.intake import UploadedFile
from checker.intake.demo_reader import LAYOUT
from tests import factory


@dataclass(frozen=True)
class Company:
    name: str
    gst_legal_name: str
    pan: str
    gstin: str
    cin: str
    incorporated: str
    address: str
    premises_address: str
    directors: dict[str, tuple[str, str, str]]  # name -> (PAN, Aadhaar, date of birth)
    holder_name: str = ""
    extra: dict[str, str] = field(default_factory=dict)
    kind: str = "private_limited"  # or "llp"


JR_ROADLINES = Company(
    name="JR Roadlines Pvt. Ltd.", gst_legal_name="JR ROADLINES PVT. LTD.", pan="AABCJ4455R", gstin="24AABCJ4455R1Z4",
    cin="U60221GJ2018PTC123456", incorporated="12/03/2018", address="Unit 12, Ashram Road, Ahmedabad, Gujarat 380009",
    premises_address="Unit 12, Ashram Road, Ahmedabad, Gujarat 380009",
    directors={"Jayesh Rajde": ("BJRPR2211L", "5678 9012 3456", "14/02/1982"), "Dhiren Rajde": ("CDRPR3322M", "6789 0123 4567", "30/09/1985")},
)

# High risk on purpose: the PAN card is a person's (holder letter P) and the GSTIN is for Maharashtra, the GST certificate shows another
# legal name, the electricity bill is for a Mumbai address, and none of it is in the registry.
SHAMSON_TRADELINK = Company(
    name="Shamson Tradelink Pvt. Ltd.", gst_legal_name="SHAMSON TRADELINK ENTERPRISES", pan="AABPS7788K", gstin="27AABPS7788K1ZU",
    cin="U51909GJ2021PTC145678", incorporated="05/08/2021", address="Office 5, CG Road, Ahmedabad, Gujarat 380006",
    premises_address="Gala 3, Andheri East, Mumbai, Maharashtra 400069",
    directors={"Khush Rajde": ("ABCPR4321K", "4567 8901 2345", "10/10/1990"), "Jeet Rajde": ("DJRPR4455N", "7890 1234 5678", "22/06/1992")},
    holder_name="Shamson Tradelink Enterprises",
)

# An LLP: a firm with designated partners. A made-up pack, everything agrees, its records are in the demo registry seed.
# (The certificate number uses the company layout the reader checks; a real LLP certificate shows an LLPIN.)
PATEL_SHAH_ASSOCIATES = Company(
    name="Patel Shah Associates LLP", gst_legal_name="PATEL SHAH ASSOCIATES LLP", pan="AAAFP6677Q", gstin="24AAAFP6677Q1ZJ",
    cin="U74900GJ2020LLP234567", incorporated="18/06/2020", address="Office 14, Law Garden Road, Ahmedabad, Gujarat 380006",
    premises_address="Office 14, Law Garden Road, Ahmedabad, Gujarat 380006",
    directors={"Tejas Patel": ("BTPPP3344R", "8901 2345 6789", "09/05/1984"), "Reena Shah": ("CRSPS5566S", "9012 3456 7890", "27/11/1987")},
    kind="llp",
)

SLOTS = ["cert_inc", "moa", "aoa", "entity_pan", "resolution", "application_form", "gst", "premises_proof"]
LLP_SLOTS = ["llp_agreement", "cert_inc", "entity_pan", "gst", "resolution", "premises_proof", "application_form"]


def slots_for(company: Company) -> list[str]:
    return (LLP_SLOTS if company.kind == "llp" else SLOTS) + [f"{doc}|{person}" for person in company.directors for doc in ("identity_doc", "person_pan")]


def lines_for(company: Company, slot: str) -> list[str]:
    doc, _, person = slot.partition("|")
    people = "; ".join(company.directors)
    values: dict[str, str] = {
        "entity_name": company.name, "incorporation_number": company.cin, "incorporation_date": company.incorporated,
        "registered_office": company.address, "director_names": people, "agreement_date": company.incorporated,
        "pan": company.pan, "formation_date": company.incorporated, "resolution_date": "20/11/2026", "signatory_names": people,
        "business_name": company.name, "business_address": company.address, "phone": "9876500001",
        "email": "accounts@" + "".join(c for c in company.name.lower() if c.isalpha()) + ".example", "people_listed": people,
        "gstin": company.gstin, "legal_name": company.gst_legal_name, "trade_name": company.name, "principal_place": company.address,
        "registration_date": company.incorporated, "constitution": "Limited Liability Partnership" if company.kind == "llp" else "Private Limited Company",
        "holder_name": company.holder_name or company.name, "address": company.premises_address, "document_date": "10/12/2026",
    }
    if person:
        pan, aadhaar, dob = company.directors[person]
        values.update({"person_name": person, "pan": pan, "aadhaar_last4": aadhaar, "date_of_birth": dob,
                       "father_name": "Mahesh Rajde", "address": "21 Satellite Road, Ahmedabad 380015"})
    title, fields = LAYOUT[doc]
    return [title] + [f"{label}: {values[key]}" for key, label in fields]


def pdf_for(company: Company, slot: str) -> UploadedFile:
    return UploadedFile(slot.replace("|", "-").replace(" ", "_").lower() + ".pdf", factory.make_pdf([lines_for(company, slot)]))


def company_pack(company: Company) -> dict[str, UploadedFile]:
    return {slot: pdf_for(company, slot) for slot in slots_for(company)}
