"""The real model client for Verification, tested against a fake SDK client: no network, no key."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from checker.intake.anthropic_model import InMemoryCounter, MissingApiKey
from checker.intake.model import DailyCapReached
from checker.verification.anthropic_flagger import AnthropicFlagger
from checker.verification.model import FlagRequest, FlagRow, ModelRefused


class FakeClient:
    def __init__(self, content: list[Any] | Exception, stop_reason: str = "tool_use") -> None:
        self.content, self.stop_reason = content, stop_reason
        self.calls: list[dict[str, Any]] = []
        self.messages = self

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if isinstance(self.content, Exception):
            raise self.content
        return SimpleNamespace(content=self.content, stop_reason=self.stop_reason)


def tool_use(payload: dict[str, Any]) -> Any:
    return SimpleNamespace(type="tool_use", name="flag_checks", input=payload)


REQUEST = FlagRequest((FlagRow("c3", "Address agrees across documents", "Addresses", "RBI", ("V1", "V1", "V2"), 0.93),))


def test_the_answer_comes_from_a_forced_tool_call_with_a_timeout_and_a_configurable_model() -> None:
    client = FakeClient([tool_use({"flags": [{"ref": "c3", "reason": "Looks residential."}]})])

    response = AnthropicFlagger(client, model="some-model").flag(REQUEST)

    assert [(p.ref, p.reason) for p in response.proposals] == [("c3", "Looks residential.")]
    (call,) = client.calls
    assert call["model"] == "some-model" and call["tool_choice"] == {"type": "tool", "name": "flag_checks"} and call["timeout"] == 60


def test_the_model_is_given_the_table_and_told_it_can_only_flag() -> None:
    client = FakeClient([tool_use({"flags": []})])

    AnthropicFlagger(client).flag(REQUEST)

    (call,) = client.calls
    assert json.loads(call["messages"][0]["content"])["rows"][0]["tokens"] == ["V1", "V1", "V2"]
    prompt = call["system"].lower()
    assert "never" in prompt and "verified" in prompt and "only flag" in prompt
    assert "flags" in call["tools"][0]["input_schema"]["properties"]
    assert set(call["tools"][0]["input_schema"]["properties"]["flags"]["items"]["properties"]) == {"ref", "reason"}


def test_the_daily_cap_stops_the_call_before_it_is_made_and_has_its_own_counter() -> None:
    client = FakeClient([tool_use({"flags": []})])
    flagger = AnthropicFlagger(client, counter=InMemoryCounter(), daily_limit=1, clock=lambda: datetime(2026, 12, 19, tzinfo=UTC))

    flagger.flag(REQUEST)
    with pytest.raises(DailyCapReached):
        flagger.flag(REQUEST)
    assert len(client.calls) == 1


def test_a_refusal_a_timeout_and_a_bad_answer_each_raise_something_the_run_can_name() -> None:
    with pytest.raises(ModelRefused):
        AnthropicFlagger(FakeClient([], stop_reason="refusal")).flag(REQUEST)

    class APITimeoutError(Exception):
        pass

    with pytest.raises(TimeoutError):
        AnthropicFlagger(FakeClient(APITimeoutError("slow"))).flag(REQUEST)
    with pytest.raises(ValueError):
        AnthropicFlagger(FakeClient([tool_use({"flags": [{"ref": 5}]})])).flag(REQUEST)
    with pytest.raises(ValueError):
        AnthropicFlagger(FakeClient([])).flag(REQUEST)


def test_without_a_key_it_refuses_to_start_and_never_names_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    with pytest.raises(MissingApiKey) as caught:
        AnthropicFlagger.from_env()
    assert "sk-" not in str(caught.value)
