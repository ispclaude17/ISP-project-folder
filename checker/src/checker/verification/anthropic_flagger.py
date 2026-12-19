"""The real model behind the `VerificationModel` seam. One forced tool call per Run, with its own daily cap.

The loop fuse from the spec (25 calls, 60 seconds, 20,000 tokens) is one call here, a 60 s timeout, and the token budget
checked in `verify`. The key comes from the environment only.
"""

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from ..intake.anthropic_model import CallCounter, InMemoryCounter, MissingApiKey
from ..intake.model import DailyCapReached
from .model import FlagProposal, FlagRequest, FlagResponse, ModelRefused

DEFAULT_MODEL = "claude-haiku-5-5"
DEFAULT_DAILY_CAP = 300
TIMEOUT_SECONDS = 60

SYSTEM_PROMPT = """Code has already checked a small-business account application and marked some checks as verified. You get a table of those checks.
Each row has a generic label, a group, and opaque tokens standing for the values that were compared (the same token means the same text), and sometimes a similarity number.

Your only job: say which verified rows still look wrong to a careful human reviewer, and why, in one plain sentence.
- You can only flag. You can never mark anything verified, failed or expired, and you have no way to change a result.
- Never guess what a token hides. Never invent a fact. If nothing looks wrong, return an empty list. Most runs should return an empty list.
- Use the ref of a row exactly as given. Do not comment on anything else. Only call the tool."""

_TOOL = {
    "name": "flag_checks",
    "description": "List the verified rows that should be looked at by a person.",
    "input_schema": {
        "type": "object",
        "properties": {
            "flags": {
                "type": "array",
                "items": {"type": "object", "properties": {"ref": {"type": "string"}, "reason": {"type": "string"}}, "required": ["ref", "reason"]},
            }
        },
        "required": ["flags"],
    },
}


class AnthropicFlagger:
    def __init__(
        self,
        client: Any,
        model: str = DEFAULT_MODEL,
        counter: CallCounter | None = None,
        daily_limit: int = DEFAULT_DAILY_CAP,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        max_tokens: int = 1000,
    ) -> None:
        self._client, self._model, self._max_tokens = client, model, max_tokens
        self._counter, self._limit, self._clock = counter or InMemoryCounter(), daily_limit, clock

    @classmethod
    def from_env(cls, counter: CallCounter | None = None) -> "AnthropicFlagger":
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise MissingApiKey("ANTHROPIC_API_KEY is not set")
        import anthropic

        return cls(
            anthropic.Anthropic(api_key=key),
            model=os.environ.get("VERIFICATION_MODEL", DEFAULT_MODEL),
            counter=counter,
            daily_limit=int(os.environ.get("VERIFICATION_DAILY_CALL_CAP", DEFAULT_DAILY_CAP)),
        )

    def flag(self, request: FlagRequest) -> FlagResponse:
        if not self._counter.take(self._clock().strftime("%Y-%m-%d"), self._limit):
            raise DailyCapReached("daily model-call cap reached")
        rows = [
            {"ref": r.ref, "label": r.label, "group": r.group, "tag": r.tag, "tokens": list(r.tokens), "similarity": r.similarity}
            for r in request.rows
        ]
        try:
            reply = self._client.messages.create(
                model=self._model, max_tokens=self._max_tokens, system=SYSTEM_PROMPT, timeout=TIMEOUT_SECONDS,
                messages=[{"role": "user", "content": json.dumps({"rows": rows})}],
                tools=[_TOOL], tool_choice={"type": "tool", "name": "flag_checks"},
            )
        except Exception as exc:
            if "timeout" in type(exc).__name__.lower():
                raise TimeoutError from exc
            raise
        if getattr(reply, "stop_reason", "") == "refusal":
            raise ModelRefused("the model declined")
        block = next((b for b in reply.content if getattr(b, "type", "") == "tool_use" and b.name == "flag_checks"), None)
        if block is None:
            raise ValueError("no tool call in the reply")
        try:
            flags = list(block.input["flags"])
            if not all(isinstance(f.get("ref"), str) and isinstance(f.get("reason"), str) for f in flags):
                raise ValueError("bad flag")
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("unexpected answer shape") from exc
        return FlagResponse(tuple(FlagProposal(f["ref"], f["reason"]) for f in flags))
