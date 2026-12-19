"""Builders for Verification tests: readings by hand, and a registry holding the clean Sharma Traders records."""

from checker.intake.models import Declared, Field, Person, Reading
from checker.verification.registry import InMemoryRegistry, RegistryRecord

SHARMA = Declared("partnership", "Sharma Traders", (Person("Asha Sharma", "partner"), Person("Ravi Sharma", "partner")))
ADDRESS = "Shop 9, Ring Road, Surat, Gujarat 395002"


def reading(doc: str, person: str | None = None, **values: str) -> Reading:
    fields = tuple(Field(k, v, 1, f"{k}: {v}", "code") for k, v in values.items())
    return Reading(doc, f"{doc}.pdf", person=person, fields=fields, file_hash=doc)


def clean_readings() -> list[Reading]:
    return [
        reading("entity_pan", pan="AAAFS1234K", entity_name="Sharma Traders"),
        reading("gst", gstin="24AAAFS1234K1ZH", legal_name="SHARMA TRADERS", trade_name="Sharma Traders", principal_place=ADDRESS),
        reading("application_form", business_name="Sharma Traders", business_address=ADDRESS),
        reading("premises_proof", holder_name="Sharma Traders", address=ADDRESS),
        reading("trade_licence", business_name="Sharma Traders", address=ADDRESS, valid_until="30/06/2027"),
        reading("firm_reg", firm_name="Sharma Traders", registration_number="GJ-SRT-2020-0457"),
        reading("partnership_deed", firm_name="Sharma Traders", address=ADDRESS, partner_names="Asha Sharma; Ravi Sharma"),
        reading("identity_doc", "Asha Sharma", person_name="Asha Sharma", expiry_date="01/01/2035"),
        reading("identity_doc", "Ravi Sharma", person_name="Ravi Sharma", expiry_date="01/01/2035"),
        reading("person_pan", "Asha Sharma", pan="ABCPS1234D", person_name="Asha Sharma"),
        reading("person_pan", "Ravi Sharma", pan="BCDPS2345E", person_name="Ravi Sharma"),
    ]


def clean_registry() -> InMemoryRegistry:
    return InMemoryRegistry(
        [
            RegistryRecord("pan", "AAAFS1234K", "pan-1", "SHARMA TRADERS"),
            RegistryRecord("pan", "ABCPS1234D", "pan-2", "ASHA SHARMA"),
            RegistryRecord("pan", "BCDPS2345E", "pan-3", "RAVI SHARMA"),
            RegistryRecord("gstin", "24AAAFS1234K1ZH", "gst-1", "SHARMA TRADERS", ADDRESS),
            RegistryRecord("registration", "GJ-SRT-2020-0457", "reg-1", "Sharma Traders"),
        ]
    )


def replaced(readings: list[Reading], doc: str, **values: str) -> list[Reading]:
    """The same readings with one document's fields changed (or the document added)."""
    return [r for r in readings if r.document_type != doc] + [reading(doc, **values)]


def without(readings: list[Reading], doc: str) -> list[Reading]:
    return [r for r in readings if r.document_type != doc]
