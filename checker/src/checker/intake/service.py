"""What the website calls: upload one file, see where the case stands, submit. Stateless: the store holds everything."""

import dataclasses
import logging
import os
import time
import re
from collections.abc import Callable
from datetime import date
from dataclasses import dataclass
from typing import Any, Protocol

from .assemble import _catalog, _specs, assemble
from .errors import IntakeError
from .explain import describe_flag
from .model import Model
from .models import ApplicationRecord, Declared, NotApplicable, Person, Reading
from ..verification import Registry, Settings, VerificationResult, verify
from ..verification.decisions import Decision, DecisionStore, auto_decide, would_approve
from ..verification.letters import LetterSettings, LetterStore, LetterWords, issue_letter
from ..verification.mail import backend_from_env
from ..verification.model import VerificationModel
from ..verification.tiers import Tier, tier_of
from ..verification.matching import normalise, similarity
from ..verification.lifecycle import StoredRun, replay
from ..verification.rules import RuleSet
from .ocr import OcrEngine
from .pack import Pack
from .read import Unclassified, UploadedFile, read_unlabelled
from .serialize import reading_from_dict, reading_to_dict, record_to_dict

# Q30 said 10, but a partnership with two partners needs 11 uploads before any retry. A setting, default 30.
UPLOADS_PER_HOUR = int(os.environ.get("INTAKE_UPLOADS_PER_HOUR", "30"))
logger = logging.getLogger(__name__)
_PERSON_DOCS = {"identity_doc", "person_pan"}


class ServiceError(Exception):
    def __init__(self, message: str, http_status: int = 400) -> None:
        super().__init__(message)
        self.http_status = http_status


_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def valid_email(value: str) -> bool:
    return bool(_EMAIL.fullmatch(value.strip()))


class RateLimited(ServiceError):
    def __init__(self) -> None:
        super().__init__("Too many uploads for this case in the last hour. Please try again later.", 429)


@dataclass(frozen=True)
class Case:
    id: str
    business_type: str
    business_name: str
    people: tuple[dict[str, str], ...]
    not_applicable: tuple[dict[str, str], ...]
    run: int
    contact_email: str = ""  # compulsory for every application; never logged


@dataclass(frozen=True)
class StoredUpload:
    slot: str
    file_path: str
    file_hash: str | None
    status: str
    error_code: str | None
    reading: dict[str, Any] | None


class Store(DecisionStore, LetterStore, Protocol):
    def get_case(self, case_id: str) -> Case | None: ...
    def download(self, path: str) -> bytes: ...
    def uploads_in_last_hour(self, case_id: str) -> int: ...
    def list_uploads(self, case_id: str) -> list[StoredUpload]: ...
    def save_upload(self, case_id: str, upload: StoredUpload) -> None: ...
    def handed_over(self, case_id: str, run: int) -> bool: ...
    def save_record(self, case_id: str, run: int, record: dict[str, Any]) -> None: ...
    def save_verification(self, case: Case, result: VerificationResult, tier: Tier) -> int:
        """Store a result as the next attempt for this case and run, and return that attempt number."""
        ...


def _declared(case: Case) -> Declared:
    return Declared(case.business_type, case.business_name, tuple(Person(p["name"], p["role"]) for p in case.people))


def _waivers(case: Case) -> tuple[NotApplicable, ...]:
    # applicant-writable JSON: ignore anything that is not {requirement_id, reason} strings
    return tuple(
        NotApplicable(n["requirement_id"], n["reason"])
        for n in case.not_applicable
        if isinstance(n, dict) and isinstance(n.get("requirement_id"), str) and isinstance(n.get("reason"), str)
    )


def _current(uploads: list[StoredUpload]) -> tuple[tuple[Reading, ...], tuple[Reading, ...]]:
    latest: dict[str, Reading] = {}
    past: list[Reading] = []
    for u in uploads:
        if u.reading is not None:
            reading = reading_from_dict(u.reading)
            past.append(reading)
            if u.status in {"added", "replaced"}:
                latest[u.slot] = reading
    return tuple(latest.values()), tuple(past)


def _summary(case: Case, readings: tuple[Reading, ...]) -> tuple[ApplicationRecord, dict[str, Any]]:
    declared = _declared(case)
    record = assemble(declared, readings, _waivers(case))
    specs = {spec.id: spec for spec in _specs(declared)}
    missing = [
        {"id": r.id, "label": r.label, "tag": r.tag, "detail": r.detail} for r in record.requirements if r.status == "missing"
    ]
    waiver_text: dict[str, str] = _catalog()["na_reason_text"]
    requirements = [
        {
            "id": r.id, "label": r.label, "tag": r.tag, "status": r.status, "detail": r.detail,
            "slots": list(spec.documents) if spec.kind != "people" else [],
            "needs": spec.n,
            "waivers": [{"code": c, "text": waiver_text.get(c, c)} for c in spec.na_reasons],
        }
        for r in record.requirements
        for spec in [specs.get(r.id)]
        if spec is not None
    ]
    labels: dict[str, str] = _catalog()["document_labels"]
    slot_labels = {
        slot: labels.get(slot.partition("|")[0], slot) + (f": {slot.partition('|')[2]}" if "|" in slot else "")
        for r in requirements
        for slot in r["slots"]  # type: ignore[attr-defined]
    }
    out = {
        "slot_labels": slot_labels,
        "requirements": requirements,
        "missing": missing,
        "complete": record.complete,
        "flags": [{"code": f.code, "text": describe_flag(f, record.requirements)} for f in record.flags],
        "refused_declarations": [dataclasses.asdict(d) for d in record.refused_declarations],
    }
    return record, out


def _case(store: Store, case_id: str) -> Case:
    case = store.get_case(case_id)
    if case is None:
        raise ServiceError("case not found", 404)  # also what a case belonging to someone else looks like
    return case


def _check_slot(case: Case, slot: str) -> None:
    document_type, _, person = slot.partition("|")
    if document_type not in _catalog()["document_fields"]:
        raise ServiceError("unknown document slot")
    if document_type in _PERSON_DOCS:
        if person not in {p["name"] for p in case.people}:
            raise ServiceError("this slot needs a person from your list")
    elif person:
        raise ServiceError("this slot does not belong to a person")


def handle_upload(
    store: Store, model: Model, ocr: OcrEngine | None, case_id: str, slot: str, file_path: str, file_name: str
) -> dict[str, Any]:
    case = _case(store, case_id)
    if store.handed_over(case.id, case.run):
        raise ServiceError("this run has already been handed over", 409)
    _check_slot(case, slot)
    if store.uploads_in_last_hour(case.id) >= UPLOADS_PER_HOUR:
        raise RateLimited()

    uploads = store.list_uploads(case.id)
    current, past = _current(uploads)
    pack = Pack(model=model, ocr=ocr)
    pack.restore(current, past)
    outcome = pack.upload(UploadedFile(file_name, store.download(file_path)), slot)

    reading = outcome.reading
    store.save_upload(
        case.id,
        StoredUpload(
            slot, file_path, reading.file_hash if reading else None, outcome.status,
            outcome.error.code if outcome.error else None, reading_to_dict(reading) if reading else None,
        ),
    )
    _, summary = _summary(case, pack.readings())
    error: IntakeError | None = outcome.error
    return {
        "status": outcome.status,
        "slot": slot,
        "error": {"code": error.code, "message": error.message, "page": error.page} if error else None,
        **summary,
    }


_CLOSE_NAME = 0.8  # a name this close to a listed person is suggested, never attached on its own


def _person_on(reading: Reading) -> str | None:
    return next((f.value for f in reading.fields if f.key == "person_name" and f.value), None)


def _save_unplaced(store: Store, case: Case, file_path: str, file_hash: str | None, status: str, error_code: str | None = None) -> None:
    # Every file the agent has looked at is stored, so the hourly limit counts it; only placed files carry a slot and a reading.
    store.save_upload(case.id, StoredUpload("unsorted", file_path, file_hash, status, error_code, None))


def handle_sort(store: Store, model: Model, ocr: OcrEngine | None, case_id: str, file_path: str, file_name: str) -> dict[str, Any]:
    """Read one dropped file with no label and place it by what it says it is (ADR 0011)."""
    case = _case(store, case_id)
    if store.handed_over(case.id, case.run):
        raise ServiceError("this run has already been handed over", 409)
    if store.uploads_in_last_hour(case.id) >= UPLOADS_PER_HOUR:
        raise RateLimited()
    current, past = _current(store.list_uploads(case.id))
    pack = Pack(model=model, ocr=ocr)
    pack.restore(current, past)

    result = read_unlabelled(UploadedFile(file_name, store.download(file_path)), model=model, ocr=ocr)
    out: dict[str, Any] = {"outcome": "unsorted", "status": None, "slot": None, "document_type": None, "suggested_person": None, "error": None}
    if isinstance(result, IntakeError):
        _save_unplaced(store, case, file_path, None, "error", result.code)
        out.update(outcome="error", status="error", error={"code": result.code, "message": result.message, "page": result.page})
    elif isinstance(result, Unclassified):
        _save_unplaced(store, case, file_path, result.file_hash, "unsorted")
    else:
        # An electricity bill can be read as a plain "utility bill"; where the business needs address proof, that is what it is.
        needed = {document for spec in _specs(_declared(case)) for slot in spec.documents for document in [slot.partition("|")[0]]}
        if result.document_type == "utility_bill" and "utility_bill" not in needed and "premises_proof" in needed:
            result = dataclasses.replace(result, document_type="premises_proof")
        out["document_type"] = result.document_type
        allowed: dict[str, list[str]] = _catalog()["document_allowed_types"]
        slot: str | None = result.document_type
        if result.document_type in allowed and case.business_type not in allowed[result.document_type]:
            _save_unplaced(store, case, file_path, result.file_hash, "not_needed")
            out["outcome"] = "not_needed"
            slot = None
        elif result.document_type in _PERSON_DOCS:
            on_card = _person_on(result)
            people = [p["name"] for p in case.people]
            exact = next((n for n in people if on_card and normalise(n) == normalise(on_card)), None)
            if exact is not None:
                slot = f"{result.document_type}|{exact}"
            else:
                slot = None
                close = max(people, key=lambda n: similarity(n, on_card or ""), default=None)
                if on_card and close is not None and similarity(close, on_card) >= _CLOSE_NAME:
                    out["suggested_person"] = close
                _save_unplaced(store, case, file_path, result.file_hash, "unsorted")
        if slot is not None:
            outcome = pack.adopt(result, slot)
            placed = outcome.reading
            store.save_upload(case.id, StoredUpload(slot, file_path, placed.file_hash if placed else None, outcome.status, None,
                                                    reading_to_dict(placed) if placed else None))
            out.update(outcome="placed", status=outcome.status, slot=slot)
            # A sole proprietor's bill is both a business proof and the address proof, so it is filed as both.
            if slot == "utility_bill" and "premises_proof" in needed:
                also = pack.adopt(result, "premises_proof")
                if also.reading is not None:
                    store.save_upload(case.id, StoredUpload("premises_proof", file_path, also.reading.file_hash, also.status, None,
                                                            reading_to_dict(also.reading)))
    _, summary = _summary(case, pack.readings())
    return {**out, **summary}


def handle_status(store: Store, case_id: str) -> dict[str, Any]:
    case = _case(store, case_id)
    current, _ = _current(store.list_uploads(case.id))
    _, summary = _summary(case, current)
    out: dict[str, Any] = {"status": "handed_over" if store.handed_over(case.id, case.run) else "open", "run": case.run, **summary}
    log = store.decisions(case.id)
    # The applicant sees the latest decision at once, the agent's or an operator's. A decision for an earlier Run is only shown while the
    # current Run is still open for upload (a request for documents, or a reopened one); once it is handed over, it is being checked again.
    if log and (log[-1].decision.run == case.run or out["status"] == "open"):
        d = log[-1]
        out["decision"] = {"decision": d.decision.decision, "reason": d.decision.reason, "by": d.decision.by, "auto": d.decision.auto,
                           "run": d.decision.run, "at": d.at}
    return out


def _verify_and_store(
    store: Store, case: Case, current: tuple[Reading, ...], record: ApplicationRecord, registry: Registry,
    today: Callable[[], date], model: VerificationModel | None, rules: RuleSet,
) -> tuple[int, VerificationResult, Tier]:
    settings = Settings.from_env(os.environ)
    result = verify(_declared(case), current, as_of=today(), registry=registry, settings=settings, record=record, model=model, rules=rules)
    tier = tier_of(result)
    return store.save_verification(case, result, tier), result, tier


def handle_submit(
    store: Store, case_id: str, registry: Registry, today: Callable[[], date] = date.today, model: VerificationModel | None = None,
    rules: RuleSet = RuleSet(), words: LetterWords | None = None,
) -> dict[str, Any]:
    case = _case(store, case_id)
    if store.handed_over(case.id, case.run):
        return {"status": "already_handed_over", "run": case.run}
    if not valid_email(case.contact_email):
        raise ServiceError("an email address is required for every application", 400)
    log = store.decisions(case.id)
    if log and log[-1].decision.decision in ("approve", "reject"):
        raise ServiceError("this application has already been decided", 409)
    current, _ = _current(store.list_uploads(case.id))
    record, summary = _summary(case, current)
    if not record.complete:
        return {"status": "incomplete", "code": "REQUIREMENT_MISSING", **summary}
    store.save_record(case.id, case.run, record_to_dict(record, current))
    # Verification starts on its own once the record is handed over (ADR 0008). It never undoes the hand-over:
    # if it fails, the record stays handed over and only a code is logged (no values).
    try:
        _, result, tier = _verify_and_store(store, case, current, record, registry, today, model, rules)
    except Exception as err:
        logger.error("VERIFICATION_FAILED %s", type(err).__name__)
        return {"status": "handed_over", "run": case.run}
    try:  # the agent decides verified and low-risk Runs (ADR 0009); a failure here leaves the Run waiting for an operator
        decision = auto_decide(store, case.id, case.run, result, tier, Settings.from_env(os.environ))
    except Exception as err:
        logger.error("DECISION_FAILED %s", type(err).__name__)
        return {"status": "handed_over", "run": case.run}
    if decision is not None:
        _tell(store, case.id, decision, words)
    return {"status": "handed_over", "run": case.run}


def _tell(store: Store, case_id: str, decision: Decision, words: LetterWords | None) -> None:
    """The applicant is told (ADR 0010); a failure here never undoes the Decision."""
    try:
        letter_settings = LetterSettings.from_env(os.environ)
        issue_letter(store, case_id, decision, letter_settings, backend_from_env(os.environ, letter_settings), words)
    except Exception as err:
        logger.error("LETTER_FAILED %s", type(err).__name__)


def recheck_waiting(
    store: Store, waiting: list[tuple[int, StoredRun]], registry: Registry, model: VerificationModel | None, rules: RuleSet,
    words: LetterWords | None = None, today: Callable[[], date] = date.today, budget: float = 25.0,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Check again the undecided applications the approved rules would change, and approve those now clean (ADR 0013).

    It never rejects and never asks for documents. It stops starting new ones after `budget` seconds (the function is
    killed at 60) and says how many are left; calling it again picks them up.
    """
    settings = Settings.from_env(os.environ)
    started, checked, left, approved = clock(), 0, 0, []
    for run, stored in waiting:
        if not replay(rules, [stored], settings).moved:
            continue
        case = store.get_case(stored.case_id)
        if case is None or case.run != run or not store.handed_over(case.id, run) or any(d.decision.run == run for d in store.decisions(case.id)):
            continue
        if clock() - started >= budget:
            left += 1
            continue
        try:
            current, _ = _current(store.list_uploads(case.id))
            record, _ = _summary(case, current)
            _, result, tier = _verify_and_store(store, case, current, record, registry, today, model, rules)
            checked += 1
            if not would_approve(result, tier, settings):
                continue
            decision = auto_decide(store, case.id, run, result, tier, settings)
        except Exception as err:
            logger.error("RECHECK_FAILED %s", type(err).__name__)
            continue
        if decision is not None:
            approved.append(case.business_name)
            _tell(store, case.id, decision, words)
    return {"checked": checked, "approved": approved, "left": left}


def handle_recheck(
    store: Store, case_id: str, registry: Registry, today: Callable[[], date] = date.today, model: VerificationModel | None = None,
    rules: RuleSet = RuleSet(),
) -> dict[str, Any]:
    """A manual re-check of a handed-over run: a new attempt stored beside the old ones, which stay unchanged."""
    case = _case(store, case_id)
    if not store.handed_over(case.id, case.run):
        raise ServiceError("this run has not been handed over yet", 409)
    current, _ = _current(store.list_uploads(case.id))
    record, _ = _summary(case, current)
    attempt, _, _ = _verify_and_store(store, case, current, record, registry, today, model, rules)
    return {"status": "rechecked", "run": case.run, "attempt": attempt}
