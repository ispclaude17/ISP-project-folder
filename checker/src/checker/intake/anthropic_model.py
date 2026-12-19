"""The real model behind the `Model` seam (ADR 0002). One bounded, forced tool call per document.

The key comes from the environment only. The model sees tokenised page text, never an identifier value.
"""

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol

from .model import DailyCapReached, ModelRequest, ModelResponse, TextProposal

DEFAULT_MODEL = "claude-haiku-5-5"
DEFAULT_DAILY_CAP = 500

SYSTEM_PROMPT = """You read one uploaded document for a small-business account application and report what it says.

Rules, with no exceptions:
- Never invent, infer, correct or fill in a value. If something is not printed in the text, leave it out.
- Every text value must come with the exact quote it was taken from, copied from the page text, and the page number. The value must appear inside the quote.
- Identifiers have been replaced by tokens like [PAN_1] or [DATE_2]. Never guess what a token hides. For a field that could match several tokens of the same kind, name the token that belongs to it in token_assignments, or leave it out if unsure.
- Classify from the whole content, using the printed words and the labelled lines. The printed heading may be missing or garbled (the text may come from OCR, with spaces lost). If the document is none of the listed types, or you are not sure, return null for document_type.
- Do not judge whether the document is genuine, valid, expired or complete. Do not comment. Only call the tool."""


class ModelError(Exception):
    """The model could not give a usable answer. The document is then passed on with model-dependent fields empty."""


class MissingApiKey(RuntimeError):
    pass


class CallCounter(Protocol):
    def take(self, day: str, limit: int) -> bool:
        """Count one call for `day` and return True, or return False if the limit is already reached."""
        ...


class InMemoryCounter:
    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    def take(self, day: str, limit: int) -> bool:
        if self._counts.get(day, 0) >= limit:
            return False
        self._counts[day] = self._counts.get(day, 0) + 1
        return True


def _tool(document_types: list[str]) -> dict[str, Any]:
    return {
        "name": "record_reading",
        "description": "Report the document type and the fields read from the document.",
        "input_schema": {
            "type": "object",
            "properties": {
                "document_type": {"type": ["string", "null"], "enum": [*document_types, None]},
                "token_assignments": {"type": "object", "additionalProperties": {"type": "string"}},
                "text_fields": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "key": {"type": "string"},
                            "value": {"type": "string"},
                            "page": {"type": "integer"},
                            "quote": {"type": "string"},
                        },
                        "required": ["key", "value", "page", "quote"],
                    },
                },
            },
            "required": ["document_type", "token_assignments", "text_fields"],
        },
    }


class AnthropicModel:
    def __init__(
        self,
        client: Any,
        model: str = DEFAULT_MODEL,
        counter: CallCounter | None = None,
        daily_limit: int = DEFAULT_DAILY_CAP,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        max_tokens: int = 2000,
    ) -> None:
        self._client = client
        self._model = model
        self._counter = counter or InMemoryCounter()
        self._limit = daily_limit
        self._clock = clock
        self._max_tokens = max_tokens

    @classmethod
    def from_env(cls, counter: CallCounter | None = None) -> "AnthropicModel":
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise MissingApiKey("ANTHROPIC_API_KEY is not set")
        import anthropic

        return cls(
            anthropic.Anthropic(api_key=key),
            model=os.environ.get("INTAKE_MODEL", DEFAULT_MODEL),
            counter=counter,
            daily_limit=int(os.environ.get("INTAKE_DAILY_CALL_CAP", DEFAULT_DAILY_CAP)),
        )

    def read(self, request: ModelRequest) -> ModelResponse:
        if not self._counter.take(self._clock().strftime("%Y-%m-%d"), self._limit):
            raise DailyCapReached("daily model-call cap reached")
        payload = {
            "pages": list(request.pages),
            "token_kinds": request.token_kinds,
            "document_types": request.document_types,
            "fields_by_type": {
                doc: [{"key": f.key, "kind": f.kind} for f in specs] for doc, specs in request.fields_by_type.items()
            },
        }
        try:
            reply = self._client.messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": json.dumps(payload)}],
                tools=[_tool(list(request.document_types))],
                tool_choice={"type": "tool", "name": "record_reading"},
            )
        except Exception as exc:
            raise ModelError("model call failed") from exc
        return self._parse(reply, request)

    @staticmethod
    def _parse(reply: Any, request: ModelRequest) -> ModelResponse:
        block = next((b for b in reply.content if getattr(b, "type", "") == "tool_use" and b.name == "record_reading"), None)
        if block is None:
            raise ModelError("no tool call in the reply")
        data = block.input
        try:
            document_type = data["document_type"]
            if document_type is not None and document_type not in request.document_types:
                raise ModelError("unknown document type")
            assignments = {str(k): str(v) for k, v in dict(data.get("token_assignments") or {}).items()}
            fields = tuple(
                TextProposal(str(f["key"]), str(f["value"]), int(f["page"]), str(f["quote"]))
                for f in list(data.get("text_fields") or [])
            )
        except ModelError:
            raise
        except Exception as exc:
            raise ModelError("unexpected answer shape") from exc
        if document_type is not None and not isinstance(document_type, str):
            raise ModelError("unexpected answer shape")
        return ModelResponse(document_type, assignments, fields)
