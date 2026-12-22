"""Google Gemini behind the same `messages.create` shape as the Claude SDK client, so every model adapter works with either.

One forced function call per request over the REST `generateContent` endpoint. The key goes in a header, never in the URL.
"""

import logging
import time
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import httpx

logger = logging.getLogger(__name__)

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
RETRY_WAIT = 2.0  # seconds; the free tier answers 429 or 503 when it is busy
MAX_WAIT = 8.0
CALL_BUDGET = 25.0  # seconds for one call with its retry: the reader tries twice and the function is killed at 60
MIN_OUTPUT_TOKENS = 4096  # Gemini counts its thinking against the output limit
_BLOCKED = {"SAFETY", "RECITATION", "LANGUAGE", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}


def _key_refused(response: httpx.Response) -> bool:
    """Used up (429), or not accepted at all: another key may still work."""
    return response.status_code in (401, 403, 429) or (response.status_code == 400 and "API_KEY_INVALID" in response.text)


class GeminiClient:
    def __init__(
        self, api_key: str | list[str], http: httpx.Client | None = None, sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._keys = [api_key] if isinstance(api_key, str) else api_key
        self._current = 0
        self._http, self._sleep, self._clock = http or httpx.Client(), sleep, clock
        self.messages = self

    def _post(self, model: str, body: dict[str, Any], deadline: float) -> httpx.Response:
        left = max(deadline - self._clock(), 1.0)
        return self._http.post(URL.format(model=model), json=body, headers={"x-goog-api-key": self._keys[self._current]}, timeout=left)

    def _send(self, model: str, body: dict[str, Any], deadline: float) -> httpx.Response:
        response = self._post(model, body, deadline)
        for _ in self._keys[1:]:
            if not _key_refused(response):
                break
            logger.warning("Gemini key %d refused with HTTP %d; trying the next", self._current + 1, response.status_code)
            self._current = (self._current + 1) % len(self._keys)
            response = self._post(model, body, deadline)
        return response

    def create(
        self, *, model: str, max_tokens: int, system: str, messages: list[dict[str, str]], tools: list[dict[str, Any]],
        tool_choice: dict[str, str], timeout: float = 30,
    ) -> Any:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": m["content"]}]} for m in messages],
            "tools": [{"functionDeclarations": [
                {"name": t["name"], "description": t["description"], "parametersJsonSchema": t["input_schema"]} for t in tools
            ]}],
            "toolConfig": {"functionCallingConfig": {"mode": "ANY", "allowedFunctionNames": [tool_choice["name"]]}},
            "generationConfig": {"maxOutputTokens": max(max_tokens, MIN_OUTPUT_TOKENS)},
        }
        deadline = self._clock() + min(timeout, CALL_BUDGET)
        response = self._send(model, body, deadline)
        wait = RETRY_WAIT
        while response.status_code in (429, 503) and wait <= MAX_WAIT and deadline - self._clock() > wait + RETRY_WAIT:
            self._sleep(wait)
            response = self._send(model, body, deadline)
            wait *= 2
        response.raise_for_status()
        data = response.json()
        candidate = (data.get("candidates") or [{}])[0]
        blocked = bool(data.get("promptFeedback", {}).get("blockReason")) or candidate.get("finishReason") in _BLOCKED
        parts = (candidate.get("content") or {}).get("parts") or []
        calls = [p["functionCall"] for p in parts if "functionCall" in p]
        return SimpleNamespace(
            content=[SimpleNamespace(type="tool_use", name=c.get("name"), input=c.get("args") or {}) for c in calls],
            stop_reason="refusal" if blocked else "tool_use",
        )
