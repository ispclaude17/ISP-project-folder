"""`assemble`: completeness, flags and conflicts, decided by code alone."""

import json
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any

from .models import (
    ApplicationRecord,
    Conflict,
    ConflictValue,
    Declared,
    Flag,
    NotApplicable,
    Reading,
    RefusedDeclaration,
    RequirementResult,
)


class UnknownBusinessType(ValueError):
    """The declared business type is not one Intake supports. A rejected input, never a guess."""


@cache
def _catalog() -> dict[str, Any]:
    text = resources.files("checker.intake").joinpath("catalog.json").read_text(encoding="utf-8")
    loaded: dict[str, Any] = json.loads(text)
    return loaded


def _norm(text: str) -> str:
    return " ".join("".join(c for c in text.lower() if c.isalnum() or c == " ").split())


def _slot(document_type: str, person: str | None) -> str:
    return f"{document_type}|{person}" if person else document_type


def _entity_requirements(business_type: str) -> list[dict[str, Any]]:
    entity_types: dict[str, Any] = _catalog()["entity_types"]
    if business_type not in entity_types:
        raise UnknownBusinessType(business_type)
    entry: dict[str, Any] = entity_types[business_type]
    if "same_as" in entry:
        return _entity_requirements(entry["same_as"]) + list(entry["extra_requirements"])
    return list(entry["requirements"])


@dataclass(frozen=True)
class _Spec:
    id: str
    label: str
    tag: str
    kind: str  # "all" | "at_least"
    documents: tuple[str, ...]
    n: int
    na_reasons: tuple[str, ...]


def _na_reasons(req: dict[str, Any]) -> tuple[str, ...]:
    if "na_reasons" in req:
        return tuple(req["na_reasons"])
    return tuple(_catalog()["bank_na_reasons"]) + tuple(req.get("extra_na_reasons", ()))


def _specs(declared: Declared) -> list[_Spec]:
    labels: dict[str, str] = _catalog()["document_labels"]
    specs: list[_Spec] = []
    for req in _entity_requirements(declared.business_type):
        documents = tuple(req["documents"])
        specs.append(
            _Spec(req["id"], req.get("label", labels[documents[0]]), req["tag"], req["kind"], documents,
                  req.get("n", 1), _na_reasons(req))
        )
    for person in declared.people:
        for req in _catalog()["person_requirements"]:
            specs.append(
                _Spec(f'{req["id"]}|{person.name}', f'{labels[req["document"]]} for {person.name}', req["tag"], "all",
                      (_slot(req["document"], person.name),), 1, _na_reasons(req))
            )
    return specs


def assemble(
    declared: Declared, readings: tuple[Reading, ...], not_applicable: tuple[NotApplicable, ...] = ()
) -> ApplicationRecord:
    specs = _specs(declared)
    by_id = {spec.id: spec for spec in specs}
    present: dict[str, Reading] = {}
    for r in readings:
        key = _slot(r.document_type, r.person)
        if key in present:
            raise ValueError(f"two readings for slot {key}: pass only the latest file per slot")
        present[key] = r

    accepted: dict[str, str] = {}
    refused: list[RefusedDeclaration] = []
    for decl in not_applicable:
        spec = by_id.get(decl.requirement_id)
        if spec is None:
            refused.append(RefusedDeclaration(decl.requirement_id, decl.reason, "UNKNOWN_REQUIREMENT"))
        elif spec.kind == "all" and spec.documents[0] in present:
            refused.append(RefusedDeclaration(decl.requirement_id, decl.reason, "NOT_NEEDED"))
        elif decl.reason not in spec.na_reasons:
            refused.append(RefusedDeclaration(decl.requirement_id, decl.reason, "NA_NOT_ALLOWED"))
        else:
            accepted[spec.id] = decl.reason

    results = [
        RequirementResult("rbi:people", "At least one person listed", "RBI", "met" if declared.people else "missing")
    ]
    for spec in specs:
        if spec.kind == "at_least":
            have = [d for d in spec.documents if d in present]
            results.append(
                RequirementResult(spec.id, spec.label, spec.tag, "met" if len(have) >= spec.n else "missing",
                                  f"{len(have)} of {spec.n} uploaded")
            )
        elif spec.documents[0] in present:
            results.append(RequirementResult(spec.id, spec.label, spec.tag, "met", present[spec.documents[0]].file_name))
        elif spec.id in accepted:
            results.append(RequirementResult(spec.id, spec.label, spec.tag, "not_applicable", accepted[spec.id]))
        else:
            results.append(RequirementResult(spec.id, spec.label, spec.tag, "missing"))

    flags = _type_flags(declared, readings) + _person_flags(declared, readings)
    flags += tuple(Flag("NOT_APPLICABLE_DECLARED", requirement_id) for requirement_id in accepted)
    return ApplicationRecord(
        tuple(results), complete=all(r.status != "missing" for r in results), flags=flags,
        conflicts=_conflicts(readings), refused_declarations=tuple(refused),
    )


def _type_flags(declared: Declared, readings: tuple[Reading, ...]) -> tuple[Flag, ...]:
    allowed: dict[str, list[str]] = _catalog()["document_allowed_types"]
    return tuple(
        Flag("TYPE_MISMATCH", r.document_type)
        for r in readings
        if r.document_type in allowed and declared.business_type not in allowed[r.document_type]
    )


def _person_flags(declared: Declared, readings: tuple[Reading, ...]) -> tuple[Flag, ...]:
    listed = {_norm(p.name) for p in declared.people}
    unlisted: dict[str, tuple[str, list[str]]] = {}
    for r in readings:
        for name in ((r.person,) if r.person else ()) + r.named_people:
            if _norm(name) not in listed:
                unlisted.setdefault(_norm(name), (name, []))[1].append(r.document_type)
    return tuple(Flag("PERSON_NOT_LISTED", name, tuple(sorted(set(docs)))) for name, docs in unlisted.values())


def _conflicts(readings: tuple[Reading, ...]) -> tuple[Conflict, ...]:
    named = [ConflictValue(r.document_type, r.business_name) for r in readings if r.business_name]
    if len({_norm(v.value) for v in named}) > 1:
        return (Conflict("business_name", tuple(named)),)
    return ()
