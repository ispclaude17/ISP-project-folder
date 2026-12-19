"""The real rule proposer against a fake SDK client: no network, no key. It sees one fragment pair and nothing else."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from checker.intake.anthropic_model import InMemoryCounter
from checker.intake.model import DailyCapReached
from checker.verification.anthropic_proposer import AnthropicProposer
from checker.verification.lifecycle import ProposalRequest, ProposedRule


class FakeClient:
    def __init__(self, payload: dict[str, Any] | Exception, stop_reason: str = "tool_use") -> None:
        self.payload, self.stop_reason = payload, stop_reason
        self.calls: list[dict[str, Any]] = []
        self.messages = self

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if isinstance(self.payload, Exception):
            raise self.payload
        block = SimpleNamespace(type="tool_use", name="propose_rule", input=self.payload)
        return SimpleNamespace(content=[block], stop_reason=self.stop_reason)


REQUEST = ProposalRequest("name", "trdrs", "traders")


def test_it_sends_only_the_pair_and_the_kind_and_can_only_answer_with_type_find_replace() -> None:
    client = FakeClient({"type": "abbreviation", "find": "trdrs", "replace": "traders"})

    proposed = AnthropicProposer(client).propose(REQUEST)

    assert proposed == ProposedRule("abbreviation", "trdrs", "traders")
    (call,) = client.calls
    assert json.loads(call["messages"][0]["content"]) == {"kind": "name", "fragment_a": "trdrs", "fragment_b": "traders"}
    schema = call["tools"][0]["input_schema"]
    assert set(schema["properties"]) == {"type", "find", "replace"} and schema["properties"]["type"]["enum"] == [
        "abbreviation", "spacing", "word_order", "spelling_variant"]
    assert call["tool_choice"] == {"type": "tool", "name": "propose_rule"} and call["timeout"] == 60
    assert "never" in call["system"].lower() and "approve" in call["system"].lower()


def test_a_reply_that_is_malformed_or_a_refusal_gives_no_suggestion_instead_of_an_error() -> None:
    assert AnthropicProposer(FakeClient({"type": 5})).propose(REQUEST) is None
    assert AnthropicProposer(FakeClient({}, stop_reason="refusal")).propose(REQUEST) is None
    assert AnthropicProposer(FakeClient(RuntimeError("boom"))).propose(REQUEST) is None


def test_the_proposer_has_its_own_daily_cap_and_the_cap_stops_the_call() -> None:
    client = FakeClient({"type": "abbreviation", "find": "a", "replace": "b"})
    proposer = AnthropicProposer(client, counter=InMemoryCounter(), daily_limit=1, clock=lambda: datetime(2026, 12, 20, tzinfo=UTC))

    proposer.propose(REQUEST)
    with pytest.raises(DailyCapReached):
        proposer.propose(REQUEST)
    assert len(client.calls) == 1
