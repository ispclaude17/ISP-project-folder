"""Fifteen made-up applications for filling the operator Workspace: clean ones, ones that raise rule suggestions, and risky ones. No real data.

Rule suggestions need the same short difference in three different applications, so:
  * four applications write "Industrial" in the address but "Indl" on the electricity bill (an address rule),
  * four write "Industries" in the name but "Inds" on the GST certificate (a name rule).
"""

from dataclasses import dataclass

from checker.intake import UploadedFile
from checker.intake.demo_reader import LAYOUT
from checker.verification.identifiers import gstin_check_char
from checker.verification.registry import RegistryRecord
from tests import factory

CITY = "Ahmedabad, Gujarat 380015"


@dataclass(frozen=True)
class Entity:
    n: int
    kind: str  # "partnership" | "private_limited"
    name: str
    people: tuple[str, ...]
    street: str  # the address on most documents, before the city line
    plan: str  # what this application is for (shown in the manifest)
    gst_name: str | None = None  # GST legal name when it differs
    bill_street: str | None = None  # the electricity bill's street when it differs
    licence_expiry: str | None = None  # adds a trade licence that has this expiry date
    in_registry: bool = True

    @property
    def pan(self) -> str:
        return f"AAA{'F' if self.kind == 'partnership' else 'C'}{self.name[0].upper()}{1100 + self.n * 37}K"

    @property
    def gstin(self) -> str:
        first14 = f"24{self.pan}1Z"
        return first14 + gstin_check_char(first14)

    @property
    def address(self) -> str:
        return f"{self.street}, {CITY}"

    @property
    def legal_name(self) -> str:
        return (self.gst_name or self.name).upper()

    def person_details(self, person: str) -> tuple[str, str, str]:
        i = self.people.index(person) + 1
        pan = f"ABC{'P'}{person.split()[-1][0].upper()}{2000 + self.n * 10 + i}{'DEFGHJKLMN'[(self.n + i) % 10]}"
        aadhaar = f"{3000 + self.n * 17 + i:04d} {4000 + self.n * 13 + i:04d} {5000 + self.n * 11 + i:04d}"
        return pan, aadhaar, f"{10 + (self.n + i) % 18:02d}/{1 + (self.n + i) % 12:02d}/{1975 + (self.n * 3 + i) % 22}"

    def registry(self) -> list[RegistryRecord]:
        if not self.in_registry:
            return []
        records = [RegistryRecord("pan", self.pan, f"pan-w{self.n}", self.name),
                   RegistryRecord("gstin", self.gstin, f"gst-w{self.n}", self.name, self.address)]
        records += [RegistryRecord("pan", self.person_details(p)[0], f"pan-w{self.n}-{i}", p) for i, p in enumerate(self.people, start=1)]
        if self.kind == "partnership":
            records.append(RegistryRecord("registration", self.reg_number, f"reg-w{self.n}", self.name))
        return records

    @property
    def reg_number(self) -> str:
        return f"GJ-AMD-2019-{1000 + self.n * 7:04d}"

    @property
    def slots(self) -> list[str]:
        base = (["partnership_deed", "firm_reg", "entity_pan", "application_form", "gst", "premises_proof", "authority_letter"]
                if self.kind == "partnership"
                else ["cert_inc", "moa", "aoa", "entity_pan", "resolution", "application_form", "gst", "premises_proof"])
        base += [f"{doc}|{p}" for p in self.people for doc in ("identity_doc", "person_pan")]
        return base + (["trade_licence"] if self.licence_expiry else [])


def lines_for(e: Entity, slot: str) -> list[str]:
    doc, _, person = slot.partition("|")
    people = "; ".join(e.people)
    bill_address = f"{e.bill_street}, {CITY}" if e.bill_street else e.address
    values = {
        "firm_name": e.name, "partner_names": people, "deed_date": "01/04/2019", "address": e.address, "profit_shares": "50:50",
        "registration_number": e.reg_number, "registration_date": "15/04/2019", "registrar": "Registrar of Firms, Gujarat",
        "pan": e.pan, "entity_name": e.name, "formation_date": "01/04/2019",
        "business_name": e.name, "business_address": e.address, "phone": f"98765{e.n:05d}",
        "email": "accounts@" + "".join(c for c in e.name.lower() if c.isalpha()) + ".example", "people_listed": people,
        "gstin": e.gstin, "legal_name": e.legal_name, "trade_name": e.name, "principal_place": e.address,
        "registration_date_gst": "01/05/2019", "constitution": "Partnership" if e.kind == "partnership" else "Private Limited Company",
        "holder_name": e.name, "document_date": "10/12/2026", "letter_date": "02/01/2026", "signatory_names": people,
        "incorporation_number": f"U51909GJ2019PTC{100000 + e.n * 111:06d}", "incorporation_date": "01/04/2019", "registered_office": e.address,
        "director_names": people, "agreement_date": "01/04/2019", "resolution_date": "20/11/2026",
        "licence_number": f"AMC/TL/2020/{e.n:03d}", "issue_date": "01/07/2020", "valid_until": e.licence_expiry or "30/06/2027",
        "issuing_authority": "Ahmedabad Municipal Corporation",
    }
    if doc == "premises_proof":
        values["address"] = bill_address
    if doc == "gst":
        values["registration_date"] = "01/05/2019"
    if person:
        pan, aadhaar, dob = e.person_details(person)
        values.update({"person_name": person, "pan": pan, "aadhaar_last4": aadhaar, "date_of_birth": dob,
                       "father_name": f"Mahesh {person.split()[-1]}", "address": "21 Satellite Road, Ahmedabad 380015"})
    title, fields = LAYOUT[doc]
    return [title] + [f"{label}: {values[key]}" for key, label in fields]


def pdf_for(e: Entity, slot: str) -> UploadedFile:
    return UploadedFile(slot.replace("|", "-").replace(" ", "_").lower() + ".pdf", factory.make_pdf([lines_for(e, slot)]))


ENTITIES: list[Entity] = [
    Entity(1, "partnership", "Patel Textiles", ("Kiran Patel", "Meena Patel"), "Shop 12, Relief Road", "clean, approved by the agent"),
    Entity(2, "private_limited", "Desai Agro Foods Pvt. Ltd.", ("Nilesh Desai", "Hetal Desai"), "Unit 4, Ashram Road", "clean company, approved by the agent"),
    Entity(3, "partnership", "Mehta Logistics", ("Rohit Mehta", "Sneha Mehta"), "Office 9, SG Highway", "clean, approved by the agent"),
    Entity(4, "private_limited", "Chauhan Foods Pvt. Ltd.", ("Ajay Chauhan", "Pooja Chauhan"), "Gala 3, CG Road", "clean company, approved by the agent"),
    Entity(5, "partnership", "Joshi Plastics", ("Harsh Joshi", "Ketan Joshi"), "Plot 21, Industrial Development Area", "address rule: Industrial Development / Indl Dev", bill_street="Plot 21, Indl Dev Area"),
    Entity(6, "private_limited", "Trivedi Steel Pvt. Ltd.", ("Mitesh Trivedi", "Rina Trivedi"), "Plot 35, Industrial Development Area", "address rule: Industrial Development / Indl Dev", bill_street="Plot 35, Indl Dev Area"),
    Entity(7, "partnership", "Bhatt Electricals", ("Jignesh Bhatt", "Komal Bhatt"), "Plot 8, Industrial Development Area", "address rule: Industrial Development / Indl Dev", bill_street="Plot 8, Indl Dev Area"),
    Entity(8, "partnership", "Pandya Ceramics", ("Dhruv Pandya", "Isha Pandya"), "Plot 14, Industrial Development Area", "address rule: Industrial Development / Indl Dev", bill_street="Plot 14, Indl Dev Area"),
    Entity(9, "partnership", "Vyas Industries", ("Sunil Vyas", "Anita Vyas"), "Shop 5, Naroda Road", "name rule: Industries / Inds", gst_name="Vyas Inds"),
    Entity(10, "partnership", "Shah Bearings Industries", ("Paresh Shah", "Dipti Shah"), "Shop 18, Kalupur Road", "name rule: Industries / Inds", gst_name="Shah Bearings Inds"),
    Entity(11, "partnership", "Modi Industries", ("Bhavin Modi", "Nisha Modi"), "Shop 2, Maninagar Road", "name rule: Industries / Inds", gst_name="Modi Inds"),
    Entity(12, "private_limited", "Kothari Industries Pvt. Ltd.", ("Alok Kothari", "Sheetal Kothari"), "Office 6, Paldi Road", "name rule: Industries / Inds", gst_name="Kothari Inds Pvt. Ltd."),
    Entity(13, "partnership", "Amin Printers", ("Jatin Amin", "Rekha Amin"), "Shop 7, Gandhi Road", "medium: the GST certificate names the firm differently, an operator decides", gst_name="Amin Print Works"),
    Entity(14, "partnership", "Rana Motors", ("Vikram Rana", "Seema Rana"), "Showroom 1, Ellisbridge Road", "high: not in the registry", in_registry=False),
    Entity(15, "partnership", "Solanki Traders", ("Manoj Solanki", "Tina Solanki"), "Shop 10, Law Garden Road", "high: the electricity bill shows another address", bill_street="Flat 40, Satellite Heights"),
]
