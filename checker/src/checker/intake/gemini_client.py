"""Google Gemini behind the same `messages.create` shape as the Claude SDK client, so every model adapter works with either.

One forced function call per request over the REST `generateContent` endpoint. The key goes in a header, never in the URL.
"""

import time
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import httpx

URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
RETRY_WAITS = (2.0, 6.0)  # seconds; the free tier answers 429 when several files arrive at once
MIN_OUTPUT_TOKENS = 4096  # Gemini counts its thinking against the output limit
_BLOCKED = {"SAFETY", "RECITATION", "LANGUAGE", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"}


class GeminiClient:
    def __init__(self, api_key: str, http: httpx.Client | None = None, sleep: Callable[[float], None] = time.sleep) -> None:
        self._key, self._http, self._sleep = api_key, http or httpx.Client(), sleep
        self.messages = self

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
        for wait in (*RETRY_WAITS, None):
            response = self._http.post(URL.format(model=model), json=body, headers={"x-goog-api-key": self._key}, timeout=timeout)
            if wait is None or response.status_code not in (429, 503):
                break
            self._sleep(wait)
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
