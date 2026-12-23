"""verify(): the one entry point. Builds every check from the catalog, runs it, and gives each exactly one status.

Only code sets a status. Names and identifiers are never logged: a log line carries a check id and a status.
"""

import dataclasses
import json
import logging
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from functools import cache
from importlib import resources
from typing import Any

from ..intake.models import ApplicationRecord, Conflict, Declared, Reading
from .identifiers import HOLDER_LETTERS, STATE_NAMES, gstin_problem, pan_shape_ok, parse_date, problem, states_in
from ..intake.model import DailyCapReached
from .matching import normalise, similarity, status_for
from .rules import RuleSet, compare
from .model import FlagRequest, FlagRow, ModelRefused, VerificationModel
from .models import Citation, CheckResult, VerificationResult
from .registry import Registry, RegistryRecord, SourceUnavailable

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    """Starting bands for turning a similarity into a status. Tuned on the test cases."""

    name_verified: float = 0.95
    name_review: float = 0.70
    address_verified: float = 0.90
    address_review: float = 0.60
    closeness_floor: float = 0.92  # a low-risk NAME difference at or above this is approved by the agent; below it the agent asks for documents
    address_closeness_floor: float = 0.85  # the same for addresses, whose review band is lower
    model_token_budget: int = 20_000  # a request estimated above this (characters / 4) is not sent

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> "Settings":
        """Bands from VERIFICATION_NAME_VERIFIED, _NAME_REVIEW, _ADDRESS_VERIFIED, _ADDRESS_REVIEW; the rest keep defaults."""
        base = cls()
        return cls(**{f.name: type(getattr(base, f.name))(environ.get(f"VERIFICATION_{f.name.upper()}", getattr(base, f.name))) for f in dataclasses.fields(cls)})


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
    found = problem(spec["validator"], value)
    status = "invalid" if found else "verified"
    return _result(spec, label, check_id, status, found or "The format and check agree.",
                   values={_slot(r): value}, citations=(_cite(r, spec["field"]),))


RETRIES = 2  # a look-up is retried twice (three tries in all) before a source counts as unavailable


def _look_up(registry: Registry, source: str, key: str, sleep: Callable[[float], None]) -> tuple[RegistryRecord | None, int, bool]:
    """(record, retries used, reachable). A record that is simply not there is an answer and is not retried."""
    for attempt in range(RETRIES + 1):
        try:
            return registry.lookup(source, key), attempt, True
        except SourceUnavailable:
            if attempt < RETRIES:
                sleep(0.5 * (attempt + 1))
    return None, RETRIES, False


def _registry(spec: dict[str, Any], r: Reading | None, registry: Registry, settings: Settings, check_id: str, label: str, sleep: Callable[[float], None], ctx: tuple[str, RuleSet]) -> CheckResult:
    key = _value(r, spec["key_field"]) if r else None
    if r is None or key is None:
        return _result(spec, label, check_id, "not_checked", "The document or value is not there to look up.")
    if spec["source"] == "pan" and not pan_shape_ok(key) or spec["source"] == "gstin" and gstin_problem(key):
        return _result(spec, label, check_id, "not_checked", "The identifier is not well formed, so it was not looked up.",
                       values={_slot(r): key}, citations=(_cite(r, spec["key_field"]),))
    record, retries, reachable = _look_up(registry, spec["source"], key, sleep)
    column = f"registry_{spec['source']}"
    cites = [_cite(r, spec["key_field"])]
    if not reachable:
        return _result(spec, label, check_id, "source_unavailable", f"The {spec['source'].upper()} register could not be reached after {RETRIES} retries.",
                       values={_slot(r): key}, retries=retries, citations=tuple(cites + [Citation("registry", column, None, None, None)]))
    if record is None:
        return _result(spec, label, check_id, "mismatch", f"No record found in the {spec['source'].upper()} register.",
                       values={_slot(r): key}, citations=tuple(cites + [Citation("registry", column, None, None, None)]))
    cites.append(Citation("registry", column, None, record.record_id))
    name = _value(r, spec["name_field"])
    if name is None:
        return _result(spec, label, check_id, "not_checked", "Record found, but the document has no name to compare.", citations=tuple(cites))
    cmp = compare([name, record.name], "name", _bands("name", settings), *ctx)
    why = cmp.why or {"verified": "Found, and the name agrees.", "needs_review": "Found, but the name is close, not identical."}.get(cmp.status, "Found, but the name differs.")
    return _result(spec, label, check_id, cmp.status, why, values={_slot(r): name, column: record.name}, similarity=cmp.score, retries=retries,
                   citations=tuple(cites), applied_rules=cmp.applied)


def _gather(readings: tuple[Reading, ...], fields: list[list[str]]) -> list[tuple[Reading, str, str]]:
    return [(r, key, v) for doc, key in fields for r in readings if r.document_type == doc and (v := _value(r, key))]


def _gather_all(readings: tuple[Reading, ...], fields: list[list[str]]) -> list[tuple[Reading, str, str]]:
    """Like _gather, but a list field is stored by Intake as several fields with one key: keep every one."""
    return [(r, key, f.value) for doc, key in fields for r in readings if r.document_type == doc for f in r.fields if f.key == key and f.value]


def _bands(measure: str, s: Settings) -> tuple[float, float]:
    return (s.name_verified, s.name_review) if measure == "name" else (s.address_verified, s.address_review)


def _agree(spec: dict[str, Any], found: list[tuple[Reading, str, str]], extra: list[tuple[str, str]], settings: Settings, label: str, ctx: tuple[str, RuleSet]) -> CheckResult:
    items = [(_slot(r), v) for r, _, v in found] + extra
    if len(items) < 2:
        return _result(spec, label, spec["id"], "not_checked", "Fewer than two values to compare.")
    measure = spec.get("measure", "name")
    cmp = compare([v for _, v in items], measure, _bands(measure, settings), *ctx)
    why = cmp.why or {"verified": "All values agree.", "needs_review": "The values are close, not identical."}.get(cmp.status, "At least two values differ.")
    return _result(spec, label, spec["id"], cmp.status, why, values=dict(items), similarity=cmp.score,
                   citations=tuple(_cite(r, k) for r, k, _ in found), applied_rules=cmp.applied)


def _not_applicable(record: ApplicationRecord | None) -> dict[str, str]:
    """Documents the applicant declared not applicable, with the reason code (single-document requirements only)."""
    if record is None:
        return {}
    return {r.id.split(":", 1)[1]: r.detail for r in record.requirements if r.status == "not_applicable" and "|" not in r.id}


def _conflict_check(conflict: Conflict, business_type: str, settings: Settings, rules: RuleSet) -> CheckResult:
    spec = {"id": f"intake_conflict:{conflict.field}", "group": "Intake conflicts", "tag": "bank"}
    label = f"Documents disagree on {conflict.field.replace('_', ' ')}"
    values = {v.document_type: v.value for v in conflict.values}
    cites = tuple(Citation("document", v.document_type) for v in conflict.values)
    if conflict.field == "business_name":  # an approved rule can explain a harmless spelling difference, and only that
        cmp = compare(list(values.values()), "name", _bands("name", settings), business_type, rules)
        if cmp.status == "verified" and cmp.applied:
            return _result(spec, label, spec["id"], "verified", cmp.why or "", values=values, similarity=cmp.score, citations=cites, applied_rules=cmp.applied)
    return _result(spec, label, spec["id"], "needs_review", "Two documents give different values. Both are kept for a person to look at.",
                   values=values, citations=cites)


def _flag_request(checks: tuple[CheckResult, ...]) -> FlagRequest:
    tokens: dict[str, str] = {}
    rows = [
        FlagRow(
            f"c{i + 1}", c.label.partition(" (")[0], c.group, c.tag,
            tuple(tokens.setdefault(normalise(v), f"V{len(tokens) + 1}") for v in c.values.values()), c.similarity,
        )
        # A check that passed under an approved rule is not shown: a person has already judged that difference, and the
        # model, which is not told about rules, reads the two spellings as a contradiction.
        for i, c in enumerate(checks) if c.status == "verified" and c.values and not c.applied_rules
    ]
    return FlagRequest(tuple(rows))


def _model_step(checks: tuple[CheckResult, ...], model: VerificationModel | None, settings: Settings) -> tuple[tuple[CheckResult, ...], str]:
    """The model may move a verified check to needs_review. Nothing else it says has any effect, and its failure never blocks the Run."""
    if model is None:
        return checks, "not_run"
    request = _flag_request(checks)
    if len(repr(request)) / 4 > settings.model_token_budget:
        return checks, "skipped: MODEL_BUDGET"
    try:
        response = model.flag(request)
    except DailyCapReached:
        return checks, "skipped: DAILY_CAP"
    except ModelRefused:
        return checks, "skipped: MODEL_REFUSED"
    except TimeoutError:
        return checks, "skipped: MODEL_TIMEOUT"
    except Exception:
        return checks, "skipped: MODEL_ERROR"
    shown = {row.ref for row in request.rows}
    reasons = {p.ref: " ".join(p.reason.split())[:200] for p in response.proposals if p.ref in shown}
    out = tuple(
        dataclasses.replace(c, status="needs_review", model_flag=reasons[f"c{i + 1}"])
        if f"c{i + 1}" in reasons and c.status == "verified" else c
        for i, c in enumerate(checks)
    )
    return out, "done"


def _first(readings: tuple[Reading, ...], doc: str) -> Reading | None:
    return next((r for r in readings if r.document_type == doc), None)


def _contains_pan(spec: dict[str, Any], readings: tuple[Reading, ...]) -> CheckResult:
    gst, pan = _first(readings, "gst"), _first(readings, "entity_pan")
    g, p = (_value(gst, "gstin") if gst else None), (_value(pan, "pan") if pan else None)
    if not (gst and pan and g and p) or gstin_problem(g) or not pan_shape_ok(p):
        return _result(spec, spec["label"], spec["id"], "not_checked", "A well-formed GSTIN and business PAN are both needed.")
    same = g[2:12] == p
    return _result(spec, spec["label"], spec["id"], "verified" if same else "mismatch",
                   "Characters 3 to 12 of the GSTIN equal the PAN." if same else "The PAN inside the GSTIN is not the business PAN.",
                   values={_slot(gst): g, _slot(pan): p}, citations=(_cite(gst, "gstin"), _cite(pan, "pan")))


def _state_address(spec: dict[str, Any], readings: tuple[Reading, ...], fields: list[list[str]]) -> CheckResult:
    gst = _first(readings, "gst")
    g = _value(gst, "gstin") if gst else None
    if not (gst and g) or gstin_problem(g):
        return _result(spec, spec["label"], spec["id"], "not_checked", "A well-formed GSTIN is needed.")
    state = g[:2]
    seen = [(r, k, v, states_in(v)) for r, k, v in _gather(readings, fields)]
    naming = [x for x in seen if x[3]]
    if not naming:
        return _result(spec, spec["label"], spec["id"], "not_checked", "No address names a state.")
    wrong = [x for x in naming if state not in x[3]]
    cites = tuple(_cite(r, k) for r, k, _, _ in naming) + (_cite(gst, "gstin"),)
    values = {_slot(r): v for r, _, v, _ in naming} | {_slot(gst): g}
    if wrong:
        return _result(spec, spec["label"], spec["id"], "mismatch", f"The GSTIN is for {STATE_NAMES[state]}, but an address names another state.", values=values, citations=cites)
    return _result(spec, spec["label"], spec["id"], "verified", f"The GSTIN state ({STATE_NAMES[state]}) matches the addresses.", values=values, citations=cites)


def _holder_type(spec: dict[str, Any], declared: Declared, readings: tuple[Reading, ...]) -> CheckResult:
    pan = _first(readings, "entity_pan")
    p = _value(pan, "pan") if pan else None
    want = HOLDER_LETTERS.get(declared.business_type)
    if not (pan and p) or not pan_shape_ok(p) or want is None:
        return _result(spec, spec["label"], spec["id"], "not_checked", "A well-formed business PAN is needed.")
    ok = p[3] == want
    return _result(spec, spec["label"], spec["id"], "verified" if ok else "mismatch",
                   f"The fourth letter fits a {declared.business_type.replace('_', ' ')}." if ok else "The fourth letter does not fit the declared business type.",
                   values={_slot(pan): f"4th letter {p[3]}", "declared": declared.business_type}, citations=(_cite(pan, "pan"),))


def _expiry(spec: dict[str, Any], r: Reading | None, as_of: date, check_id: str, label: str) -> CheckResult:
    text = _value(r, spec["field"]) if r else None
    if r is None or text is None:
        return _result(spec, label, check_id, "not_checked", "The document or its end date is not there to check.")
    end = parse_date(text)
    cites, values = (_cite(r, spec["field"]),), {_slot(r): text}
    if end is None:
        return _result(spec, label, check_id, "needs_review", "The end date could not be read as a date.", values=values, citations=cites)
    if end < as_of:
        return _result(spec, label, check_id, "expired", "It ended before the as-of date.", values=values, citations=cites)
    return _result(spec, label, check_id, "verified", "It is valid on the as-of date.", values=values, citations=cites)


def _split_names(value: str) -> list[str]:
    return [n.strip() for n in re.split(r"[;,]|\band\b", value) if n.strip()]


def _one_to_one(declared: list[str], listed: list[str]) -> dict[str, float]:
    """Match each declared person to a different listed name, best pairs first, so one listed name cannot stand for two people."""
    pairs = sorted(((similarity(d, n), d, i) for d in declared for i, n in enumerate(listed)), reverse=True)
    best: dict[str, float] = {}
    used: set[int] = set()
    for score, d, i in pairs:
        if d not in best and i not in used:
            best[d] = score
            used.add(i)
    return {d: best.get(d, 0.0) for d in declared}


def _declared_people(spec: dict[str, Any], declared: Declared, found: list[tuple[Reading, str, str]], settings: Settings) -> CheckResult:
    if not declared.people or not found:
        return _result(spec, spec["label"], spec["id"], "not_checked", "No declared people or no document listing people.")
    listed = [n for _, _, v in found for n in _split_names(v)]
    best = _one_to_one([p.name for p in declared.people], listed)
    low = min(best.values())
    status = status_for(low, settings.name_verified, settings.name_review)
    missing = [n for n, sc in best.items() if sc < settings.name_review]
    why = "Every declared person is listed." if status == "verified" else (
        "A declared person is not listed in the documents." if missing else "A declared person's name is close, not identical.")
    by_document: dict[str, list[str]] = {}
    for r, _, v in found:  # a document lists several people: keep them all, not just the last
        by_document.setdefault(_slot(r), []).append(v)
    return _result(spec, spec["label"], spec["id"], status, why, values={k: "; ".join(v) for k, v in by_document.items()}, similarity=low,
                   citations=tuple(_cite(r, k) for r, k, _ in found))


def _person_name(spec: dict[str, Any], person: str, readings: tuple[Reading, ...], settings: Settings) -> CheckResult:
    docs = [(r, k) for r in readings if r.person == person for k in ("person_name",) if _value(r, k)]
    check_id, label = f"{spec['id']}:{person}", f"{spec['label']} ({person})"
    if not docs:
        return _result(spec, label, check_id, "not_checked", "No document for this person has a name to compare.")
    items = [("declared", person)] + [(_slot(r), v) for r, k in docs if (v := _value(r, k))]
    low = min(similarity(a[1], b[1]) for i, a in enumerate(items) for b in items[i + 1 :])
    status = status_for(low, settings.name_verified, settings.name_review)
    why = {"verified": "The name agrees.", "needs_review": "The name is close, not identical."}.get(status, "The name on a document differs.")
    return _result(spec, label, check_id, status, why, values=dict(items), similarity=low, citations=tuple(_cite(r, k) for r, k in docs))


def verify(declared: Declared, readings: tuple[Reading, ...], *, as_of: date, registry: Registry, settings: Settings = Settings(), sleep: Callable[[float], None] = time.sleep, record: ApplicationRecord | None = None, model: VerificationModel | None = None, rules: RuleSet = RuleSet()) -> VerificationResult:
    catalog = _catalog()
    declared_na = _not_applicable(record)
    out: list[CheckResult] = []
    for spec in catalog["checks"]:
        if "applies" in spec and declared.business_type not in spec["applies"]:
            continue  # this check does not exist for this business type
        kind = spec["kind"]
        if kind in {"format", "registry"}:
            docs = [r for r in readings if r.document_type == spec["document"]]
            targets: list[Reading | None] = list(docs) if (spec.get("per_reading") and docs) else [docs[0] if docs else None]
            if targets == [None] and spec["document"] in declared_na:
                out.append(_result(spec, spec["label"], spec["id"], "not_checked", f"Declared not applicable: {declared_na[spec['document']]}."))
                continue
            for r in targets:
                suffix = f":{r.person}" if (spec.get("per_reading") and r and r.person) else ""
                label = spec["label"] + (f" ({r.person})" if suffix and r else "")
                check_id = spec["id"] + suffix
                out.append(_format(spec, r, check_id, label) if kind == "format" else _registry(spec, r, registry, settings, check_id, label, sleep, (declared.business_type, rules)))
        elif kind == "contains_pan":
            out.append(_contains_pan(spec, readings))
        elif kind == "state_address":
            out.append(_state_address(spec, readings, catalog[spec["fields"]]))
        elif kind == "holder_type":
            out.append(_holder_type(spec, declared, readings))
        elif kind == "expiry":
            docs = [r for r in readings if r.document_type == spec["document"]]
            for r in (docs if (spec.get("per_reading") and docs) else [docs[0] if docs else None]):
                suffix = f":{r.person}" if (spec.get("per_reading") and r and r.person) else ""
                out.append(_expiry(spec, r, as_of, spec["id"] + suffix, spec["label"] + (f" ({r.person})" if suffix and r else "")))
        elif kind == "declared_people":
            out.append(_declared_people(spec, declared, _gather_all(readings, catalog[spec["fields"]]), settings))
        elif kind == "person_name":
            if declared.people:
                out.extend(_person_name(spec, p.name, readings, settings) for p in declared.people)
            else:
                out.append(_result(spec, spec["label"], spec["id"], "not_checked", "No declared people."))
        elif kind == "agree":
            out.append(_agree(spec, _gather(readings, catalog[spec["fields"]]), [], settings, spec["label"], (declared.business_type, rules)))
        elif kind == "declared_name":
            found = _gather(readings, catalog[spec["fields"]])
            if not found:
                out.append(_result(spec, spec["label"], spec["id"], "not_checked", "No document name to compare with."))
            else:
                cmp = compare([declared.business_name] + [v for _, _, v in found], "name", _bands("name", settings), declared.business_type, rules)
                why = cmp.why or {"verified": "The declared name agrees.", "needs_review": "The declared name is close, not identical."}.get(cmp.status, "The declared name differs.")
                out.append(_result(spec, spec["label"], spec["id"], cmp.status, why,
                                   values={"declared": declared.business_name, **{_slot(r): v for r, _, v in found}},
                                   similarity=cmp.score, citations=tuple(_cite(r, k) for r, k, _ in found), applied_rules=cmp.applied))
    if record:
        out.extend(_conflict_check(c, declared.business_type, settings, rules) for c in record.conflicts)
    checks, step = _model_step(tuple(out), model, settings)
    return VerificationResult(as_of, checks, flags=record.flags if record else (), model_step=step, rule_set_version=rules.version)
