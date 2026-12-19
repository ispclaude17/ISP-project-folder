"""The model behind `RuleProposer`: sees one guarded fragment pair and can only name a rule type for that same pair.

It cannot approve, apply or write a status: `ProposedRule` has no such field, and code re-checks the answer against the pair.
The key comes from the environment only.
"""

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from ..intake.anthropic_model import CallCounter, InMemoryCounter, MissingApiKey
from ..intake.model import DailyCapReached
from .anthropic_flagger import DEFAULT_MODEL, TIMEOUT_SECONDS
from .lifecycle import ProposalRequest, ProposedRule
from .rules import RULE_TYPES

DEFAULT_DAILY_CAP = 100

SYSTEM_PROMPT = """Two short word fragments appeared in different spellings of the same business name or address in several applications.
Say which kind of harmless rewrite would make them equal, choosing only from the allowed types, and give the two fragments back exactly as shown.
- You never approve or apply anything: a person decides. You never say a check passed.
- Use only the two fragments you are given. Do not add words. If they are not a harmless spelling difference, still answer with the closest type; a person will reject it.
Only call the tool."""

_TOOL = {
    "name": "propose_rule",
    "description": "Name the rule type that would make the two fragments equal.",
    "input_schema": {
        "type": "object",
        "properties": {
            "type": {"type": "string", "enum": list(RULE_TYPES)},
            "find": {"type": "string"},
            "replace": {"type": "string"},
        },
        "required": ["type", "find", "replace"],
    },
}


class AnthropicProposer:
    def __init__(
        self, client: Any, model: str = DEFAULT_MODEL, counter: CallCounter | None = None, daily_limit: int = DEFAULT_DAILY_CAP,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._client, self._model = client, model
        self._counter, self._limit, self._clock = counter or InMemoryCounter(), daily_limit, clock

    @classmethod
    def from_env(cls, counter: CallCounter | None = None) -> "AnthropicProposer":
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise MissingApiKey("ANTHROPIC_API_KEY is not set")
        import anthropic

        return cls(
            anthropic.Anthropic(api_key=key), model=os.environ.get("VERIFICATION_MODEL", DEFAULT_MODEL), counter=counter,
            daily_limit=int(os.environ.get("VERIFICATION_SUGGESTION_DAILY_CAP", DEFAULT_DAILY_CAP)),
        )

    def propose(self, request: ProposalRequest) -> ProposedRule | None:
        if not self._counter.take(self._clock().strftime("%Y-%m-%d"), self._limit):
            raise DailyCapReached("daily model-call cap reached")
        payload = {"kind": request.kind, "fragment_a": request.a, "fragment_b": request.b}
        try:
            reply = self._client.messages.create(
                model=self._model, max_tokens=300, system=SYSTEM_PROMPT, timeout=TIMEOUT_SECONDS,
                messages=[{"role": "user", "content": json.dumps(payload)}], tools=[_TOOL], tool_choice={"type": "tool", "name": "propose_rule"},
            )
            if getattr(reply, "stop_reason", "") == "refusal":
                return None
            block = next(b for b in reply.content if getattr(b, "type", "") == "tool_use" and b.name == "propose_rule")
            data = block.input
            if not all(isinstance(data.get(k), str) for k in ("type", "find", "replace")):
                return None
            return ProposedRule(data["type"], data["find"], data["replace"])
        except Exception:
            return None  # no suggestion this time; the difference stays an ordinary needs_review
