"""OCR behind an interface (ADR 0004). The real engine runs locally, so no document goes to another vendor."""

from typing import Any, Protocol


class OcrEngine(Protocol):
    def read(self, image: bytes) -> str: ...


class RapidOcrEngine:
    """RapidOCR with onnxruntime: pip-installable, no system program needed. Loads lazily (about 7 s once)."""

    def __init__(self) -> None:
        self._engine: Any = None

    def read(self, image: bytes) -> str:
        if self._engine is None:
            from rapidocr_onnxruntime import RapidOCR

            self._engine = RapidOCR()
        result, _ = self._engine(image)
        return "\n".join(str(item[1]) for item in (result or []))
