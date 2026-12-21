"""A pack: one current file per slot, earlier files kept in history, results cached by file hash."""

import dataclasses
import hashlib
from dataclasses import dataclass, field

from .errors import IntakeError
from .model import Model
from .models import Reading
from .ocr import OcrEngine
from .assemble import _slot
from .read import Limits, UploadedFile, read_document


@dataclass(frozen=True)
class UploadOutcome:
    status: str  # "added" | "replaced" | "already_uploaded" | "error"
    reading: Reading | None = None
    error: IntakeError | None = None


@dataclass
class Pack:
    model: Model
    ocr: OcrEngine | None = None
    limits: Limits = field(default_factory=Limits)
    _current: dict[str, Reading] = field(default_factory=dict)
    _history: dict[str, list[Reading]] = field(default_factory=dict)
    _cache: dict[tuple[str, str], Reading | IntakeError] = field(default_factory=dict)

    def upload(self, file: UploadedFile, slot: str) -> UploadOutcome:
        key = (hashlib.sha256(file.content).hexdigest(), slot)
        current = self._current.get(slot)
        if current is not None and current.file_hash == key[0]:
            return UploadOutcome("already_uploaded", current)
        if key not in self._cache:
            self._cache[key] = read_document(file, slot, model=self.model, ocr=self.ocr, limits=self.limits)
        result = self._cache[key]
        if isinstance(result, IntakeError):
            return UploadOutcome("error", error=result)
        if current is not None:
            self._history.setdefault(slot, []).append(current)
        self._current[slot] = result
        return UploadOutcome("replaced" if current is not None else "added", result)

    def adopt(self, reading: Reading, slot: str) -> UploadOutcome:
        """Place a reading the sorter already made (the person is set from the slot) instead of reading the file again."""
        document_type, _, person = slot.partition("|")
        placed = dataclasses.replace(reading, document_type=document_type, person=person or None)
        current = self._current.get(slot)
        if current is not None and current.file_hash == placed.file_hash:
            return UploadOutcome("already_uploaded", current)
        self._cache[(placed.file_hash, slot)] = placed
        if current is not None:
            self._history.setdefault(slot, []).append(current)
        self._current[slot] = placed
        return UploadOutcome("replaced" if current is not None else "added", placed)

    def restore(self, current: tuple[Reading, ...], past: tuple[Reading, ...] = ()) -> None:
        """Rebuild a pack from stored readings (the service is stateless between calls)."""
        for reading in current:
            self._current[_slot(reading.document_type, reading.person)] = reading
        for reading in current + past:
            self._cache[(reading.file_hash, _slot(reading.document_type, reading.person))] = reading

    def readings(self) -> tuple[Reading, ...]:
        return tuple(self._current.values())

    def history(self, slot: str) -> tuple[Reading, ...]:
        return tuple(self._history.get(slot, ()))
