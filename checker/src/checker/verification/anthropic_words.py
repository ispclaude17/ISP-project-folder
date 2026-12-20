"""The model behind `LetterWords` (ADR 0010): it words an opening and a closing for a Letter and sees only the outcome.

It never sees the reason, the business name, the address or the applicant's email; code inserts those and screens what comes back.
It has its own daily cap. The key comes from the environment only.
"""

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from ..intake.anthropic_model import CallCounter, InMemoryCounter, MissingApiKey
from ..intake.model import DailyCapReached
from .anthropic_flagger import DEFAULT_MODEL, TIMEOUT_SECONDS
from .letters import Wording
from .model import ModelRefused

DEFAULT_DAILY_CAP = 300

SYSTEM_PROMPT = """You write two short passages for an email to a small-business owner about the outcome of their business account application.
You are told only the outcome: approve, more (we need more documents from them) or reject.
- Write an opening of one or two sentences and a closing of one sentence. Plain, warm, professional English.
- State only the outcome you were given. Never add any other fact about the application, the business, the documents or the bank's process.
- Use no names, no numbers, no links, no email addresses and no markup. Do not mention the reason, checks, risk, scores, who decided, or how the decision was reached.
- Do not promise anything that was not given to you (for example a date, a fee, or a next step).
Only call the tool."""

_TOOL = {
    "name": "write_wording",
    "description": "The opening and the closing of the email.",
    "input_schema": {"type": "object", "properties": {"opening": {"type": "string"}, "closing": {"type": "string"}}, "required": ["opening", "closing"]},
}


class AnthropicWords:
    def __init__(
        self, client: Any, model: str = DEFAULT_MODEL, counter: CallCounter | None = None, daily_limit: int = DEFAULT_DAILY_CAP,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._client, self._model = client, model
        self._counter, self._limit, self._clock = counter or InMemoryCounter(), daily_limit, clock

    @classmethod
    def from_env(cls, counter: CallCounter | None = None) -> "AnthropicWords":
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise MissingApiKey("ANTHROPIC_API_KEY is not set")
        import anthropic

        return cls(anthropic.Anthropic(api_key=key), model=os.environ.get("LETTER_MODEL", DEFAULT_MODEL), counter=counter,
                   daily_limit=int(os.environ.get("LETTER_DAILY_CALL_CAP", DEFAULT_DAILY_CAP)))

    def word(self, outcome: str) -> Wording:
        if not self._counter.take(self._clock().strftime("%Y-%m-%d"), self._limit):
            raise DailyCapReached("daily model-call cap reached")
        try:
            reply = self._client.messages.create(
                model=self._model, max_tokens=400, system=SYSTEM_PROMPT, timeout=TIMEOUT_SECONDS,
                messages=[{"role": "user", "content": json.dumps({"outcome": outcome})}], tools=[_TOOL], tool_choice={"type": "tool", "name": "write_wording"},
            )
        except Exception as exc:
            if "timeout" in type(exc).__name__.lower():
                raise TimeoutError from exc
            raise
        if getattr(reply, "stop_reason", "") == "refusal":
            raise ModelRefused("the model declined")
        block = next((b for b in reply.content if getattr(b, "type", "") == "tool_use" and b.name == "write_wording"), None)
        if block is None:
            raise ValueError("no tool call in the reply")
        data = block.input
        if not (isinstance(data.get("opening"), str) and isinstance(data.get("closing"), str)):
            raise ValueError("unexpected answer shape")
        return Wording(data["opening"], data["closing"])
