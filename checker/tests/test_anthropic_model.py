"""The real model client, tested against a fake SDK client: no network, no key."""

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from checker.intake import FieldSpec, ModelRequest, TextProposal
from checker.intake.model import DailyCapReached
from checker.intake.anthropic_model import AnthropicModel, InMemoryCounter, MissingApiKey, ModelError


class FakeClient:
    def __init__(self, content: list[Any] | Exception) -> None:
        self.content = content
        self.calls: list[dict[str, Any]] = []
        self.messages = self

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if isinstance(self.content, Exception):
            raise self.content
        return SimpleNamespace(content=self.content)


def tool_use(payload: dict[str, Any]) -> Any:
    return SimpleNamespace(type="tool_use", name="record_reading", input=payload)


GOOD = {
    "document_type": "gst",
    "token_assignments": {"date_of_birth": "[DATE_1]"},
    "text_fields": [{"key": "legal_name", "value": "SHARMA TRADERS", "page": 1, "quote": "Legal name: SHARMA TRADERS"}],
}
REQUEST = ModelRequest(
    pages=("GST CERTIFICATE\nRegistration number: [GSTIN_1]\nLegal name: SHARMA TRADERS",),
    token_kinds={"[GSTIN_1]": "gstin", "[DATE_1]": "date"},
    document_types={"gst": "GST certificate", "trade_licence": "Trade licence"},
    fields_by_type={"gst": (FieldSpec("gstin", "gstin"), FieldSpec("legal_name", "text"))},
)


def test_the_answer_is_read_from_a_forced_tool_call_and_the_model_name_is_a_setting() -> None:
    client = FakeClient([tool_use(GOOD)])

    response = AnthropicModel(client, model="some-model-id").read(REQUEST)

    assert response.document_type == "gst"
    assert response.token_assignments == {"date_of_birth": "[DATE_1]"}
    assert response.text_fields == (TextProposal("legal_name", "SHARMA TRADERS", 1, "Legal name: SHARMA TRADERS"),)
    (call,) = client.calls
    assert call["model"] == "some-model-id"
    assert call["tool_choice"] == {"type": "tool", "name": "record_reading"}


def test_the_model_sees_only_tokenised_text_and_is_told_not_to_invent_values() -> None:
    client = FakeClient([tool_use(GOOD)])

    AnthropicModel(client).read(REQUEST)

    (call,) = client.calls
    sent = repr(call)
    assert "[GSTIN_1]" in sent and "Legal name: SHARMA TRADERS" in sent
    assert "never invent" in call["system"].lower()
    assert "heading" in call["system"].lower()  # classify from the whole content, the heading may be missing


@pytest.mark.parametrize(
    "content",
    [[], [SimpleNamespace(type="text", text="I think it is a GST certificate")], [tool_use({"document_type": 5})]],
)
def test_an_answer_that_is_not_the_expected_shape_is_a_model_error(content: list[Any]) -> None:
    with pytest.raises(ModelError):
        AnthropicModel(FakeClient(content)).read(REQUEST)


def test_a_document_type_the_model_makes_up_is_a_model_error() -> None:
    with pytest.raises(ModelError):
        AnthropicModel(FakeClient([tool_use({**GOOD, "document_type": "passport"})])).read(REQUEST)


def test_the_daily_cap_stops_calls_without_reaching_the_api_and_resets_the_next_day() -> None:
    client = FakeClient([tool_use(GOOD)])
    now = [datetime(2026, 12, 20, 10, tzinfo=UTC)]
    model = AnthropicModel(client, counter=InMemoryCounter(), daily_limit=2, clock=lambda: now[0])

    model.read(REQUEST)
    model.read(REQUEST)
    with pytest.raises(DailyCapReached):
        model.read(REQUEST)
    assert len(client.calls) == 2

    now[0] = datetime(2026, 12, 21, 0, 1, tzinfo=UTC)
    model.read(REQUEST)
    assert len(client.calls) == 3


def test_an_api_failure_surfaces_as_a_model_error_so_the_document_is_passed_on() -> None:
    with pytest.raises(ModelError):
        AnthropicModel(FakeClient(RuntimeError("network down"))).read(REQUEST)


def test_a_missing_key_is_reported_without_echoing_anything(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    with pytest.raises(MissingApiKey, match="ANTHROPIC_API_KEY"):
        AnthropicModel.from_env()
