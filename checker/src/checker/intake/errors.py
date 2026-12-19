"""Intake's only two stopping errors. Messages are fixed text: never a value from the document."""

from dataclasses import dataclass

SUPPORTED_FORMATS = "PDF, JPG, PNG"

ERROR_MESSAGES = {
    "FORMAT_UNSUPPORTED": f"This file format is not supported. Supported formats: {SUPPORTED_FORMATS}.",
    "FILE_TOO_LARGE": "This file is larger than the 10 MB limit.",
    "TOO_MANY_PAGES": "This document has more than 20 pages.",
    "FILE_CORRUPT_OR_LOCKED": "This file is damaged or password protected and cannot be opened.",
    "FILE_UNREADABLE": "No readable English text was found on this page.",
    "WRONG_DOCUMENT": "The content of this file does not match the document it was uploaded for.",
}


@dataclass(frozen=True)
class IntakeError:
    code: str
    slot: str
    page: int | None = None
    error_class: str = "wrong_or_unsupported_file"

    @property
    def message(self) -> str:
        return ERROR_MESSAGES[self.code]
