"""The Gemini client has the same shape as the Claude SDK client, so every model adapter works with either. No network, no real key."""

import json
from typing import Any

import httpx
import pytest

from checker.intake import FieldSpec, ModelRequest
from checker.intake.anthropic_model import AnthropicModel, ModelError
from checker.intake.gemini_client import GeminiClient
from checker.intake.llm import MissingApiKey, client_from_env, has_key
from checker.verification.anthropic_words import AnthropicWords
from checker.verification.model import ModelRefused

REQUEST = ModelRequest(
    pages=("GST CERTIFICATE\nLegal name: SHARMA TRADERS",), token_kinds={}, document_types={"gst": "GST certificate"},
    fields_by_type={"gst": (FieldSpec("legal_name", "text"),)},
)


class Api:
    def __init__(self, *replies: httpx.Response) -> None:
        self.replies, self.requests, self.waits = list(replies), [], []  # type: ignore[var-annotated]

    def client(self) -> GeminiClient:
        def handle(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]

        return GeminiClient("test-key", http=httpx.Client(transport=httpx.MockTransport(handle)), sleep=self.waits.append)


def called(name: str, args: dict[str, Any]) -> httpx.Response:
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"functionCall": {"name": name, "args": args}}]}, "finishReason": "STOP"}]})


ANSWER = {"document_type": "gst", "token_assignments": {}, "text_fields": [{"key": "legal_name", "value": "SHARMA TRADERS", "page": 1, "quote": "Legal name: SHARMA TRADERS"}]}


def test_the_document_reader_works_over_gemini() -> None:
    api = Api(called("record_reading", ANSWER))

    response = AnthropicModel(api.client(), model="gemini-test").read(REQUEST)

    assert response.document_type == "gst" and response.text_fields[0].value == "SHARMA TRADERS"
    (sent,) = api.requests
    assert str(sent.url) == "https://generativelanguage.googleapis.com/v1beta/models/gemini-test:generateContent"
    assert sent.headers["x-goog-api-key"] == "test-key" and "test-key" not in str(sent.url)
    body = json.loads(sent.content)
    assert body["toolConfig"]["functionCallingConfig"] == {"mode": "ANY", "allowedFunctionNames": ["record_reading"]}
    assert body["tools"][0]["functionDeclarations"][0]["name"] == "record_reading"
    assert "Never invent" in body["systemInstruction"]["parts"][0]["text"]
    assert "SHARMA TRADERS" in body["contents"][0]["parts"][0]["text"]


def test_a_busy_free_tier_is_retried_after_a_short_wait() -> None:
    api = Api(httpx.Response(429), called("record_reading", ANSWER))

    assert AnthropicModel(api.client()).read(REQUEST).document_type == "gst"
    assert len(api.requests) == 2 and len(api.waits) == 1


def test_an_error_from_gemini_is_a_model_error_without_the_key() -> None:
    api = Api(httpx.Response(400, json={"error": {"message": "bad"}}))

    with pytest.raises(ModelError) as error:
        AnthropicModel(api.client()).read(REQUEST)

    assert "test-key" not in str(error.value.__cause__)


@pytest.mark.parametrize("payload", [
    {"candidates": [{"finishReason": "SAFETY"}]},
    {"promptFeedback": {"blockReason": "SAFETY"}},
])
def test_a_blocked_reply_is_a_refusal(payload: dict[str, Any]) -> None:
    with pytest.raises(ModelRefused):
        AnthropicWords(Api(httpx.Response(200, json=payload)).client()).word("approve")


def test_the_key_decides_the_provider_and_claude_wins_when_both_are_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert not has_key()
    with pytest.raises(MissingApiKey):
        client_from_env()

    monkeypatch.setenv("GEMINI_API_KEY", "g-test")
    client, model = client_from_env()
    assert has_key() and isinstance(client, GeminiClient) and model.startswith("gemini-")

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-not-a-real-key")
    client, model = client_from_env()
    assert not isinstance(client, GeminiClient) and model.startswith("claude-")


def test_one_call_never_waits_longer_than_its_budget() -> None:
    now = [0.0]
    limits: list[float] = []

    def handle(request: httpx.Request) -> httpx.Response:
        limits.append(request.extensions["timeout"]["read"])
        now[0] += 24.0  # a very slow "busy" answer
        return httpx.Response(503)

    client = GeminiClient("test-key", http=httpx.Client(transport=httpx.MockTransport(handle)), sleep=lambda _: None, clock=lambda: now[0])

    with pytest.raises(ModelError):
        AnthropicModel(client).read(REQUEST)

    assert limits == [25.0]  # no retry once the time is used up


@pytest.mark.parametrize("refusal", [
    httpx.Response(429),
    httpx.Response(400, json={"error": {"details": [{"reason": "API_KEY_INVALID"}]}}),
])
def test_a_used_up_or_bad_key_hands_over_to_the_next_one(refusal: httpx.Response) -> None:
    used: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        used.append(request.headers["x-goog-api-key"])
        return refusal if used[-1] == "first" else called("record_reading", ANSWER)

    client = GeminiClient(["first", "second"], http=httpx.Client(transport=httpx.MockTransport(handle)), sleep=lambda _: None)

    assert AnthropicModel(client).read(REQUEST).document_type == "gst"
    assert AnthropicModel(client).read(REQUEST).document_type == "gst"
    assert used == ["first", "second", "second"]  # the key that worked is tried first next time


def test_extra_keys_are_read_from_numbered_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "a")
    monkeypatch.setenv("GEMINI_API_KEY_3", "c")

    client, _ = client_from_env()

    assert client._keys == ["a", "c"]
