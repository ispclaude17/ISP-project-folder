"""Plain-dict forms of readings and records, for the database and the website."""

import dataclasses
from typing import Any

from .models import ApplicationRecord, Field, Reading


def reading_to_dict(reading: Reading) -> dict[str, Any]:
    return dataclasses.asdict(reading)


def reading_from_dict(data: dict[str, Any]) -> Reading:
    fields = tuple(
        Field(f["key"], f["value"], f["page"], f["quote"], f["method"], tuple(f["span"]) if f["span"] else None)
        for f in data["fields"]
    )
    return Reading(
        data["document_type"], data["file_name"], data["person"], data["business_name"], tuple(data["named_people"]),
        data["model_says_complete"], fields, data["file_hash"], data["classified_by"],
    )


def record_to_dict(record: ApplicationRecord, readings: tuple[Reading, ...]) -> dict[str, Any]:
    out = dataclasses.asdict(record)
    out["documents"] = [reading_to_dict(r) for r in readings]
    return out
