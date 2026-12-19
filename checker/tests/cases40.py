"""About 40 reproducible made-up cases: 20 honest spelling variants and 20 planted faults, each with its expected status written down.

Everything here is invented (ADR 0003). The honest cases are ordinary businesses whose documents spell one word differently;
the planted ones each carry one real fault that no rule should ever hide.
"""

import dataclasses
from dataclasses import dataclass
from datetime import date

from checker.intake.models import Declared, Reading
from checker.verification import InMemoryRegistry, RegistryRecord, VerificationResult, verify
from checker.verification.identifiers import gstin_check_char
from checker.verification.rules import RuleSet

from tests.verification_helpers import ADDRESS, SHARMA, clean_readings, clean_registry, reading, replaced

AS_OF = date(2026, 12, 19)
SURNAMES = ["Patel", "Rao", "Iyer", "Mehta", "Shah", "Nair", "Das", "Bose", "Khan", "Joshi", "Menon", "Gupta", "Kulkarni", "Reddy", "Pillai",
            "Verma", "Chopra", "Banerjee", "Naidu", "Thakur"]


@dataclass(frozen=True)
class Case:
    case_id: str
    kind: str  # "honest" | "planted"
    readings: tuple[Reading, ...]
    registry: InMemoryRegistry
    business_name: str
    expect: dict[str, str]  # check id -> the status it must have once rules are applied
    note: str


def _swap(text: str, name: str, address: str) -> str:
    return text.replace("Sharma Traders", name).replace("SHARMA TRADERS", name.upper()).replace(ADDRESS, address)


def _base(name: str, address: str = ADDRESS) -> tuple[list[Reading], InMemoryRegistry]:
    readings = [Reading(r.document_type, r.file_name, person=r.person, file_hash=r.file_hash,
                        fields=tuple(dataclasses.replace(f, value=f.value and _swap(f.value, name, address), quote=f.quote and _swap(f.quote, name, address)) for f in r.fields))
                for r in clean_readings()]
    records = [RegistryRecord(r.source, r.key, r.record_id, _swap(r.name, name, address), r.address and _swap(r.address, name, address))
               for r in clean_registry()._records.values()]
    return readings, InMemoryRegistry(records)


def _gst(readings: list[Reading], legal: str, trade: str, place: str = ADDRESS, gstin: str = "24AAAFS1234K1ZH") -> list[Reading]:
    return replaced(readings, "gst", gstin=gstin, legal_name=legal, trade_name=trade, principal_place=place)


def _gstin_for(state: str) -> str:
    body = f"{state}AAAFS1234K1Z"
    return body + gstin_check_char(body)


def cases() -> list[Case]:
    out: list[Case] = []
    n = iter(range(1, 100))

    def add(kind: str, name: str, readings: list[Reading], registry: InMemoryRegistry, expect: dict[str, str], note: str) -> None:
        out.append(Case(f"{kind[0]}{next(n):02d}", kind, tuple(readings), registry, name, expect, note))

    ok = {"business_name_agrees": "verified", "declared_name_agrees": "verified", "address_agrees": "verified", "gstin_registry": "verified"}
    # honest A (7): "Trdrs" for "Traders" on the GST certificate
    for s in SURNAMES[:7]:
        name = f"{s} Traders"
        r, reg = _base(name)
        add("honest", name, _gst(r, name.upper().replace("TRADERS", "TRDRS"), name.replace("Traders", "Trdrs")), reg, ok, "Trdrs for Traders")
    # honest B (7): "Entprs" for "Enterprises"
    for s in SURNAMES[7:14]:
        name = f"{s} Enterprises"
        r, reg = _base(name)
        add("honest", name, _gst(r, name.upper().replace("ENTERPRISES", "ENTPRS"), name.replace("Enterprises", "Entprs")), reg, ok, "Entprs for Enterprises")
    # honest C (6): the premises proof writes "Srt, Gj" for "Surat, Gujarat"
    for s in SURNAMES[14:]:
        name = f"{s} Stores"
        r, reg = _base(name)
        add("honest", name, replaced(r, "premises_proof", holder_name=name, address="Shop 9, Ring Road, Srt, Gj 395002"), reg, ok, "Srt, Gj for Surat, Gujarat")
    # planted (20)
    for s in SURNAMES[:4]:  # a different business on the GST certificate
        name = f"{s} Traders"
        r, reg = _base(name)
        add("planted", name, _gst(r, f"{s.upper()} HARDWARE", f"{s} Hardware"), reg, {"business_name_agrees": "mismatch"}, "another business's GST certificate")
    for s in SURNAMES[4:8]:  # a near-miss name that is a different word, not a spelling
        name = f"{s} Traders"
        r, reg = _base(name)
        add("planted", name, _gst(r, f"{s.upper()} TRADING", f"{s} Trading"), reg, {"business_name_agrees": "needs_review"}, "Trading for Traders")
    for s in SURNAMES[8:11]:  # the premises are somewhere else
        name = f"{s} Traders"
        r, reg = _base(name)
        add("planted", name, replaced(r, "premises_proof", holder_name=name, address="Plot 22, Navrangpura, Ahmedabad 380009"), reg,
            {"address_agrees": "mismatch"}, "different address")
    for s in SURNAMES[11:14]:  # the PAN register holds another name
        name = f"{s} Traders"
        r, reg = _base(name)
        records = [RegistryRecord(x.source, x.key, x.record_id, "SOMEONE ELSE TRADERS" if x.key == "AAAFS1234K" else x.name, x.address)
                   for x in reg._records.values()]
        add("planted", name, r, InMemoryRegistry(records), {"pan_registry": "mismatch"}, "PAN register holds another name")
    for s in SURNAMES[14:17]:  # a Maharashtra GSTIN on a Gujarat address
        name = f"{s} Traders"
        r, reg = _base(name)
        add("planted", name, _gst(r, name.upper(), name, gstin=_gstin_for("27")), reg, {"gstin_state_matches_address": "mismatch"}, "state 27 on a Gujarat address")
    for s in SURNAMES[17:19]:  # an expired licence
        name = f"{s} Traders"
        r, reg = _base(name)
        add("planted", name, replaced(r, "trade_licence", business_name=name, address=ADDRESS, valid_until="30/06/2025"), reg, {"trade_licence_valid": "expired"}, "expired licence")
    name = f"{SURNAMES[19]} Traders"  # a registration number nobody issued
    r, reg = _base(name)
    add("planted", name, replaced(r, "firm_reg", firm_name=name, registration_number="GJ-SRT-2020-9999"), reg, {"registration_registry": "mismatch"}, "no such registration")
    return out


def run_case(case: Case, rules: RuleSet) -> VerificationResult:
    declared = Declared("partnership", case.business_name, SHARMA.people)
    return verify(declared, case.readings, as_of=AS_OF, registry=case.registry, rules=rules)
