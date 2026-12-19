"""verify(): the one entry point. Builds every check from the catalog, runs it, and gives each exactly one status.

Only code sets a status. Names and identifiers are never logged: a log line carries a check id and a status.
"""

import dataclasses
import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from functools import cache
from importlib import resources
from typing import Any

from ..intake.models import Declared, Reading
from .identifiers import gstin_problem, pan_shape_ok
from .matching import similarity, status_for
from .models import Citation, CheckResult, VerificationResult
from .registry import Registry

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    """Starting bands for turning a similarity into a status. Tuned on the test cases."""

    name_verified: float = 0.95
    name_review: float = 0.70
    address_verified: float = 0.90
    address_review: float = 0.60

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> "Settings":
        """Bands from VERIFICATION_NAME_VERIFIED, _NAME_REVIEW, _ADDRESS_VERIFIED, _ADDRESS_REVIEW; the rest keep defaults."""
        base = cls()
        return cls(**{f.name: float(environ.get(f"VERIFICATION_{f.name.upper()}", getattr(base, f.name))) for f in dataclasses.fields(cls)})


@cache
def _catalog() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(resources.files("checker.verification").joinpath("catalog.json").read_text())
    return data


def _slot(r: Reading) -> str:
    return f"{r.document_type}|{r.person}" if r.person else r.document_type


def _value(r: Reading, key: str) -> str | None:
    f = r.field(key)
    return f.value if f and f.value else None


def _cite(r: Reading, key: str) -> Citation:
    f = r.field(key)
    return Citation("document", _slot(r), f.page if f else None, None, f.quote if f else None)


def _result(spec: dict[str, Any], label: str, check_id: str, status: str, why: str, **extra: Any) -> CheckResult:
    logger.debug("check %s %s", spec["id"], status)  # the catalog id only: a per-person id would carry a name
    partly = spec.get("partly")
    return CheckResult(check_id, spec["group"], label, spec["tag"], status, why, partly_confirmed=partly, **extra)


def _format(spec: dict[str, Any], r: Reading | None, check_id: str, label: str) -> CheckResult:
    value = _value(r, spec["field"]) if r else None
    if r is None or value is None:
        return _result(spec, label, check_id, "not_checked", "The document or value is not there to check.")
    problem = None if (spec["validator"] == "pan" and pan_shape_ok(value)) else (
        "The PAN does not have the right shape." if spec["validator"] == "pan" else gstin_problem(value)
    )
    status = "invalid" if problem else "verified"
    return _result(spec, label, check_id, status, problem or "The format and check agree.",
                   values={_slot(r): value}, citations=(_cite(r, spec["field"]),))


def _registry(spec: dict[str, Any], r: Reading | None, registry: Registry, settings: Settings, check_id: str, label: str) -> CheckResult:
    key = _value(r, spec["key_field"]) if r else None
    if r is None or key is None:
        return _result(spec, label, check_id, "not_checked", "The document or value is not there to look up.")
    if spec["source"] == "pan" and not pan_shape_ok(key) or spec["source"] == "gstin" and gstin_problem(key):
        return _result(spec, label, check_id, "not_checked", "The identifier is not well formed, so it was not looked up.",
                       values={_slot(r): key}, citations=(_cite(r, spec["key_field"]),))
    record = registry.lookup(spec["source"], key)
    column = f"registry_{spec['source']}"
    cites = [_cite(r, spec["key_field"])]
    if record is None:
        return _result(spec, label, check_id, "mismatch", f"No record found in the {spec['source'].upper()} register.",
                       values={_slot(r): key}, citations=tuple(cites + [Citation("registry", column, None, None, None)]))
    cites.append(Citation("registry", column, None, record.record_id))
    name = _value(r, spec["name_field"])
    if name is None:
        return _result(spec, label, check_id, "not_checked", "Record found, but the document has no name to compare.", citations=tuple(cites))
    score = similarity(name, record.name)
    status = status_for(score, settings.name_verified, settings.name_review)
    why = {"verified": "Found, and the name agrees.", "needs_review": "Found, but the name is close, not identical."}.get(status, "Found, but the name differs.")
    return _result(spec, label, check_id, status, why, values={_slot(r): name, column: record.name}, similarity=score, citations=tuple(cites))


def _gather(readings: tuple[Reading, ...], fields: list[list[str]]) -> list[tuple[Reading, str, str]]:
    return [(r, key, v) for doc, key in fields for r in readings if r.document_type == doc and (v := _value(r, key))]


def _bands(measure: str, s: Settings) -> tuple[float, float]:
    return (s.name_verified, s.name_review) if measure == "name" else (s.address_verified, s.address_review)


def _agree(spec: dict[str, Any], found: list[tuple[Reading, str, str]], extra: list[tuple[str, str]], settings: Settings, label: str) -> CheckResult:
    items = [(_slot(r), v) for r, _, v in found] + extra
    if len(items) < 2:
        return _result(spec, label, spec["id"], "not_checked", "Fewer than two values to compare.")
    measure = spec.get("measure", "name")
    scores = [similarity(a[1], b[1]) for i, a in enumerate(items) for b in items[i + 1 :]]
    low = min(scores)
    status = status_for(low, *_bands(measure, settings))
    why = {"verified": "All values agree.", "needs_review": "The values are close, not identical."}.get(status, "At least two values differ.")
    return _result(spec, label, spec["id"], status, why, values=dict(items), similarity=low,
                   citations=tuple(_cite(r, k) for r, k, _ in found))


def verify(declared: Declared, readings: tuple[Reading, ...], *, as_of: date, registry: Registry, settings: Settings = Settings()) -> VerificationResult:
    catalog = _catalog()
    out: list[CheckResult] = []
    for spec in catalog["checks"]:
        kind = spec["kind"]
        if kind in {"format", "registry"}:
            docs = [r for r in readings if r.document_type == spec["document"]]
            targets: list[Reading | None] = list(docs) if (spec.get("per_reading") and docs) else [docs[0] if docs else None]
            for r in targets:
                suffix = f":{r.person}" if (spec.get("per_reading") and r and r.person) else ""
                label = spec["label"] + (f" ({r.person})" if suffix and r else "")
                check_id = spec["id"] + suffix
                out.append(_format(spec, r, check_id, label) if kind == "format" else _registry(spec, r, registry, settings, check_id, label))
        elif kind == "agree":
            out.append(_agree(spec, _gather(readings, catalog[spec["fields"]]), [], settings, spec["label"]))
        elif kind == "declared_name":
            found = _gather(readings, catalog[spec["fields"]])
            if not found:
                out.append(_result(spec, spec["label"], spec["id"], "not_checked", "No document name to compare with."))
            else:
                scores = [similarity(declared.business_name, v) for _, _, v in found]
                status = status_for(min(scores), settings.name_verified, settings.name_review)
                why = {"verified": "The declared name agrees.", "needs_review": "The declared name is close, not identical."}.get(status, "The declared name differs.")
                out.append(_result(spec, spec["label"], spec["id"], status, why,
                                   values={"declared": declared.business_name, **{_slot(r): v for r, _, v in found}},
                                   similarity=min(scores), citations=tuple(_cite(r, k) for r, k, _ in found)))
    return VerificationResult(as_of, tuple(out))
