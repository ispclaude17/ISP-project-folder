"""The AI wording (ADR 0010): the model words an opening and closing from the outcome alone; code screens it and falls back to the fixed template."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from checker.intake.anthropic_model import InMemoryCounter
from checker.intake.model import DailyCapReached
from checker.verification.anthropic_words import AnthropicWords
from checker.verification.decisions import Decision
from checker.verification.letters import Wording, check_wording, issue_letter
from checker.verification.model import ModelRefused

from tests.test_letters import MemoryLetters, RecordingBackend, SETTINGS

APPROVE = Decision("approve", "Agent", True, "verified", "Every check was verified.", 1, "d1")
MORE = Decision("more", "Priya", False, "high", "Please send an electricity bill showing the shop address.", 1, "d2")
REJECT = Decision("reject", "Priya", False, "high", "The business is not eligible for this account type.", 1, "d3")
GOOD = {"approve": Wording("Wonderful news: we are glad to tell you that your application has gone through.", "We look forward to working with you."),
        "more": Wording("Thank you for applying. Before we can go on, there is one thing we still need from you.", "We will take another look as soon as you reply."),
        "reject": Wording("Thank you for applying. After looking at your application we are unable to go ahead with it.", "We appreciate the time you took to apply.")}


class Words:
    """A stand-in model: remembers what it was asked and answers as the test says."""

    def __init__(self, answer: Wording | Exception | None = None) -> None:
        self.answer = answer
        self.asked: list[str] = []

    def word(self, outcome: str) -> Wording:
        self.asked.append(outcome)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer or GOOD[outcome]


def issue(d: Decision, words: Any) -> tuple[MemoryLetters, Any]:
    store = MemoryLetters()
    stored = issue_letter(store, "c1", d, SETTINGS, RecordingBackend(store.events), words)
    return store, stored


# ---- what the model is asked, and what the letter keeps ---------------------------------------------------------------

def test_the_model_is_asked_only_for_the_outcome() -> None:
    words = Words()

    issue(MORE, words)

    assert words.asked == ["more"]


def test_the_letter_uses_the_models_opening_and_closing_but_the_facts_stay_in_their_fixed_places() -> None:
    store, _ = issue(MORE, Words())
    letter = store.rows[0][2]

    assert GOOD["more"].opening in letter.body_text and GOOD["more"].closing in letter.body_text
    assert "Sharma Traders" in letter.body_text and MORE.reason in letter.body_text and "https://apply.example/#/intake" in letter.body_text
    assert letter.subject == "Sharma Traders: we need more documents for your application" and SETTINGS.footer in letter.body_text
    assert letter.wording == "model" and letter.wording_note is None


def test_without_a_model_the_fixed_template_is_used_and_says_so() -> None:
    store, _ = issue(APPROVE, None)

    assert store.rows[0][2].wording == "template" and store.rows[0][2].wording_note is None and "Good news" in store.rows[0][2].body_text


# ---- when the model fails or misbehaves the template goes out ----------------------------------------------------------

@pytest.mark.parametrize(("error", "code"), [
    (RuntimeError("boom"), "MODEL_ERROR"), (TimeoutError(), "MODEL_TIMEOUT"), (ModelRefused("no"), "MODEL_REFUSED"), (DailyCapReached("cap"), "DAILY_CAP"),
])
def test_a_model_that_fails_gives_the_fixed_template_and_a_reason_code_and_the_letter_is_still_sent(error: Exception, code: str) -> None:
    store, stored = issue(REJECT, Words(error))

    letter = store.rows[0][2]
    assert letter.wording == "template" and letter.wording_note == code and "we cannot approve it" in letter.body_text
    assert stored is not None and stored.status == "recorded" and "delivered" in store.events


@pytest.mark.parametrize("bad", [
    Wording("Your application for Sharma Traders is approved.", "Thanks."),  # adds the business name
    Wording("We reviewed your case and the reason is: The business is not eligible for this account type.", "Thanks."),  # repeats the reason
    Wording("Good news, you scored 0.91 on our checks.", "Thanks."),  # a number, and a score
    Wording("It was a high risk case but we are glad to help.", "Thanks."),  # internal detail
    Wording("Visit https://evil.example to continue.", "Thanks."),  # a link
    Wording("Write to us at help@x.example.", "Thanks."),  # an address
    Wording("We have looked at your application.\\n\\nSecond paragraph.", "Thanks."),  # not one short passage
    Wording("x" * 400, "Thanks."),  # too long
    Wording("", "Thanks."),  # empty
    Wording("<b>Great</b> news.", "Thanks."),  # markup
])
def test_wording_that_adds_a_fact_or_breaks_a_rule_is_refused_and_the_template_is_used(bad: Wording) -> None:
    store, _ = issue(replace(REJECT) if "eligible" in bad.opening else APPROVE, Words(bad))

    letter = store.rows[0][2]
    assert letter.wording == "template" and letter.wording_note == "MODEL_REJECTED" and (bad.opening == "" or bad.opening not in letter.body_text)


@pytest.mark.parametrize(("d", "opening"), [
    (REJECT, "Congratulations, you are approved!"), (APPROVE, "Unfortunately we cannot go ahead."), (MORE, "Good news: you are approved."), (MORE, "We have declined your application."),
])
def test_wording_that_contradicts_the_outcome_is_refused(d: Decision, opening: str) -> None:
    store, _ = issue(d, Words(Wording(opening, "Thanks.")))

    assert store.rows[0][2].wording == "template" and store.rows[0][2].wording_note == "MODEL_REJECTED"


def test_check_wording_names_the_kinds_of_problem_and_passes_good_wording() -> None:
    assert check_wording(GOOD["approve"], "approve", "Sharma Traders", APPROVE.reason) == []
    assert check_wording(Wording("Risk tier high, see https://x.example", "ok"), "approve", "Sharma Traders", "r") != []


def test_a_model_never_changes_the_subject_the_address_or_the_footer() -> None:
    store, _ = issue(APPROVE, Words(Wording("Hello there, great news.", "All the best.")))

    letter = store.rows[0][2]
    assert letter.subject == "Your application for Sharma Traders was approved" and letter.to_email == "asha@sharmatraders.example" and SETTINGS.footer in letter.body_text


# ---- the real client, against a fake SDK client -----------------------------------------------------------------------

class FakeClient:
    def __init__(self, payload: dict[str, Any] | Exception, stop_reason: str = "tool_use") -> None:
        self.payload, self.stop_reason = payload, stop_reason
        self.calls: list[dict[str, Any]] = []
        self.messages = self

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if isinstance(self.payload, Exception):
            raise self.payload
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="write_wording", input=self.payload)], stop_reason=self.stop_reason)


def test_the_real_client_sends_only_the_outcome_and_can_only_answer_with_an_opening_and_a_closing() -> None:
    client = FakeClient({"opening": "Good news.", "closing": "Thanks."})

    got = AnthropicWords(client, model="some-model").word("approve")

    assert got == Wording("Good news.", "Thanks.")
    (call,) = client.calls
    assert json.loads(call["messages"][0]["content"]) == {"outcome": "approve"} and call["model"] == "some-model" and call["timeout"] == 60
    assert call["tool_choice"] == {"type": "tool", "name": "write_wording"} and set(call["tools"][0]["input_schema"]["properties"]) == {"opening", "closing"}
    prompt = call["system"].lower()
    assert "never" in prompt and "do not mention" in prompt and "no names" in prompt


def test_the_real_client_has_its_own_daily_cap_and_reports_refusals_timeouts_and_bad_answers() -> None:
    capped = AnthropicWords(FakeClient({"opening": "a", "closing": "b"}), counter=InMemoryCounter(), daily_limit=1, clock=lambda: datetime(2026, 12, 20, tzinfo=UTC))
    capped.word("approve")
    with pytest.raises(DailyCapReached):
        capped.word("approve")

    with pytest.raises(ModelRefused):
        AnthropicWords(FakeClient({}, stop_reason="refusal")).word("approve")

    class APITimeoutError(Exception):
        pass

    with pytest.raises(TimeoutError):
        AnthropicWords(FakeClient(APITimeoutError("slow"))).word("approve")
    with pytest.raises(ValueError):
        AnthropicWords(FakeClient({"opening": 5})).word("approve")


def test_without_a_key_it_refuses_to_start_and_never_names_one(monkeypatch: pytest.MonkeyPatch) -> None:
    from checker.intake.anthropic_model import MissingApiKey

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    with pytest.raises(MissingApiKey) as caught:
        AnthropicWords.from_env()
    assert "sk-" not in str(caught.value)


def test_a_one_word_operator_note_does_not_throw_away_the_wording() -> None:
    wording = Wording("We are pleased to tell you that your application has been approved.", "Thank you for choosing us.")

    assert check_wording(wording, "approve", "Patel Shah Associates LLP", "Approved") == []
    assert "the reason" in check_wording(wording, "approve", "Patel Shah Associates LLP", "your application has been approved")
