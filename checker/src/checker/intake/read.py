"""`read_document`: limits, text extraction, classification, and fields that are grounded in the document."""

import hashlib
import io
import logging
from dataclasses import dataclass
from functools import cache
from typing import Any

from pypdf import PdfReader

from .errors import IntakeError
from .grounding import locate
from .model import DailyCapReached, FieldSpec, Model, ModelRequest, ModelResponse
from .ocr import OcrEngine
from .models import Field, Reading
from .patterns import Candidate, detokenise, mask_aadhaar, tokenise
from .assemble import _catalog  # the catalog is data; read-only use

logger = logging.getLogger(__name__)

_MAGIC = {"pdf": b"%PDF-", "jpg": b"\xff\xd8\xff", "jpeg": b"\xff\xd8\xff", "png": b"\x89PNG\r\n\x1a\n"}
_MIN_READABLE_CHARS = 20
_MODEL_ATTEMPTS = 2
_MODEL_TOKEN_BUDGET = 20_000
_PATTERN_KINDS = {"pan", "gstin", "cin", "udyam", "aadhaar", "phone", "email", "date"}


@dataclass(frozen=True)
class UploadedFile:
    name: str
    content: bytes


@dataclass(frozen=True)
class Limits:
    max_bytes: int = 10 * 1024 * 1024
    max_pages: int = 20


def _readable(text: str) -> bool:
    return sum(c.isalnum() for c in text) >= _MIN_READABLE_CHARS


@cache
def _specs() -> dict[str, tuple[FieldSpec, ...]]:
    raw: dict[str, list[dict[str, str]]] = _catalog()["document_fields"]
    return {doc: tuple(FieldSpec(f["key"], f["kind"]) for f in fields) for doc, fields in raw.items()}


def _call_model(model: Model, request: ModelRequest) -> ModelResponse | None:
    if sum(len(p) for p in request.pages) / 4 > _MODEL_TOKEN_BUDGET:
        return None
    for _ in range(_MODEL_ATTEMPTS):
        try:
            return model.read(request)
        except DailyCapReached:
            raise
        except Exception:
            logger.debug("model call failed")  # a code only: never document text
    return None


def _empty(key: str) -> Field:
    return Field(key, None, None, None, "none")


def _code_or_chosen(
    spec: FieldSpec, doc_specs: tuple[FieldSpec, ...], candidates: dict[str, Candidate], answer: ModelResponse | None
) -> Field:
    pool = {c.value.replace(" ", ""): c for c in candidates.values() if c.kind == spec.kind}
    sharing = [s for s in doc_specs if s.kind == spec.kind]
    chosen: Candidate | None = None
    method = "none"
    if len(pool) == 1 and len(sharing) == 1:
        chosen, method = next(iter(pool.values())), "code"
    elif pool and answer is not None:
        token = answer.token_assignments.get(spec.key)
        if token in candidates and candidates[token].kind == spec.kind:
            chosen, method = candidates[token], "model-chose"
    if chosen is None:
        return _empty(spec.key)
    value = chosen.value
    if spec.kind == "aadhaar":
        value = mask_aadhaar(value)[-4:]
    return Field(spec.key, value, chosen.page, mask_aadhaar(chosen.value), method, (chosen.start, chosen.end))


def _grounded(
    proposal_key: str, proposals: list[Any], original: tuple[str, ...], tokenised: tuple[str, ...],
    candidates: dict[str, Candidate],
) -> list[Field]:
    out: list[Field] = []
    for p in proposals:
        if not 1 <= p.page <= len(tokenised):
            continue
        quote_span = locate(tokenised[p.page - 1], p.quote)
        if quote_span is None:
            continue
        quote_text = tokenised[p.page - 1][quote_span[0] : quote_span[1]]
        value_span = locate(quote_text, p.value)
        if value_span is None:
            continue
        value = detokenise(quote_text[value_span[0] : value_span[1]], candidates)
        quote = detokenise(quote_text, candidates)
        out.append(Field(proposal_key, value, p.page, quote, "model-quoted", locate(original[p.page - 1], quote)))
    return out


def _build_fields(
    document_type: str, answer: ModelResponse | None, original: tuple[str, ...], tokenised: tuple[str, ...],
    candidates: dict[str, Candidate],
) -> tuple[Field, ...]:
    doc_specs = _specs()[document_type]
    fields: list[Field] = []
    for spec in doc_specs:
        if spec.kind in _PATTERN_KINDS:
            fields.append(_code_or_chosen(spec, doc_specs, candidates, answer))
            continue
        proposals = [p for p in (answer.text_fields if answer else ()) if p.key == spec.key]
        grounded = _grounded(spec.key, proposals, original, tokenised, candidates)
        if spec.kind == "text_list":
            fields += grounded or [_empty(spec.key)]
        else:
            fields.append(grounded[0] if grounded else _empty(spec.key))
    return tuple(fields)


def _render_pages(content: bytes) -> list[bytes]:
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(content)
    images: list[bytes] = []
    for page in document:
        buffer = io.BytesIO()
        page.render(scale=2).to_pil().save(buffer, format="PNG")
        images.append(buffer.getvalue())
    return images


def _extract_pages(
    file: UploadedFile, extension: str, slot: str, limits: Limits, ocr: OcrEngine | None
) -> tuple[str, ...] | IntakeError:
    try:
        if extension == "pdf":
            reader = PdfReader(io.BytesIO(file.content))
            if reader.is_encrypted:
                return IntakeError("FILE_CORRUPT_OR_LOCKED", slot)
            if len(reader.pages) > limits.max_pages:
                return IntakeError("TOO_MANY_PAGES", slot)
            pages = tuple(page.extract_text() or "" for page in reader.pages)
            if ocr is None or any(_readable(p) for p in pages):
                return pages
            return tuple(ocr.read(image) for image in _render_pages(file.content))
        return (ocr.read(file.content),) if ocr is not None else ("",)
    except Exception as e:
        logger.error("could not extract pages: %s", type(e).__name__)  # the kind only: never file content
        return IntakeError("FILE_CORRUPT_OR_LOCKED", slot)


@dataclass(frozen=True)
class Unclassified:
    """The reader could not tell what kind of document this file is."""

    file_hash: str


def read_document(
    file: UploadedFile, slot: str, *, model: Model, ocr: OcrEngine | None = None, limits: Limits = Limits()
) -> Reading | IntakeError:
    """Read a file for the slot it is labelled for. A label the content clearly contradicts is WRONG_DOCUMENT."""
    document_type, _, _ = slot.partition("|")
    if document_type not in _specs():
        raise ValueError(f"unknown slot {slot!r}")
    result = _read(file, slot, model=model, ocr=ocr, limits=limits)
    assert not isinstance(result, Unclassified)  # a labelled read always has a type
    return result


def read_unlabelled(
    file: UploadedFile, *, model: Model, ocr: OcrEngine | None = None, limits: Limits = Limits()
) -> Reading | IntakeError | Unclassified:
    """Read a file with no label: the content decides the document type (ADR 0011). The person is not set here."""
    return _read(file, None, model=model, ocr=ocr, limits=limits)


def _read(
    file: UploadedFile, slot: str | None, *, model: Model, ocr: OcrEngine | None, limits: Limits
) -> Reading | IntakeError | Unclassified:
    label = slot or "file"
    document_type, _, person = (slot or "").partition("|")
    extension = file.name.rsplit(".", 1)[-1].lower() if "." in file.name else ""
    if extension not in _MAGIC:
        return IntakeError("FORMAT_UNSUPPORTED", label)
    if len(file.content) > limits.max_bytes:
        return IntakeError("FILE_TOO_LARGE", label)
    if not file.content.startswith(_MAGIC[extension]):
        return IntakeError("FILE_CORRUPT_OR_LOCKED", label)

    pages = _extract_pages(file, extension, label, limits, ocr)
    if isinstance(pages, IntakeError):
        return pages
    if not _readable("".join(pages)):
        first_empty = next((i + 1 for i, text in enumerate(pages) if not _readable(text)), 1)
        return IntakeError("FILE_UNREADABLE", label, page=first_empty)

    tokenised, candidates = tokenise(pages)
    catalog = _catalog()
    request = ModelRequest(
        pages=tokenised,
        token_kinds={t: c.kind for t, c in candidates.items()},
        document_types=dict(catalog["document_labels"]),
        fields_by_type=_specs(),
    )
    answer = _call_model(model, request)
    classified_by = "model"
    if slot is None:
        if answer is None or answer.document_type not in _specs():
            return Unclassified(hashlib.sha256(file.content).hexdigest())
        document_type = answer.document_type
    elif answer is None:
        classified_by = "label_only"
    # A utility bill is what address proof usually is, so a bill read as one is not the wrong document there.
    elif answer.document_type != document_type and (document_type, answer.document_type) != ("premises_proof", "utility_bill"):
        return IntakeError("WRONG_DOCUMENT", label)

    fields = _build_fields(document_type, answer, pages, tokenised, candidates)
    name_keys: list[str] = catalog["business_name_keys"]
    people_keys: list[str] = catalog["people_keys"]
    business_name = next((f.value for k in name_keys for f in fields if f.key == k and f.value), None)
    named = tuple(f.value for f in fields if f.key in people_keys and f.value)
    logger.debug("read slot=%s type=%s fields=%d", slot, document_type, len(fields))
    return Reading(
        document_type, file.name, person or None, business_name, named,
        fields=fields, file_hash=hashlib.sha256(file.content).hexdigest(), classified_by=classified_by,
    )
