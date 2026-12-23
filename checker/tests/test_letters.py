"""Letters (ADR 0010): composed from a Decision only, screened, written to the Outbox first, one per Decision."""

import logging
from dataclasses import dataclass, field, replace

import pytest

from checker.verification.decisions import Decision
from checker.verification.letters import (
    Delivery, Letter, LetterRejected, LetterSettings, StoredLetter, compose_letter, issue_letter, screen,
)

SETTINGS = LetterSettings("Onboarding Checker", "no-reply@checker.example", "https://apply.example", "Questions? Reply to this email.")
APPROVE = Decision("approve", "Agent", True, "verified", "Every check was verified.", 1, "d1")
MORE = Decision("more", "Priya", False, "high", "Please send an electricity bill showing the shop address.", 1, "d2")
REJECT = Decision("reject", "Priya", False, "high", "The business is not eligible for this account type.", 2, "d3")


def make(d: Decision, **kw: object) -> Letter:
    return compose_letter(d, "Sharma Traders", "asha@sharmatraders.example", SETTINGS, **kw)  # type: ignore[arg-type]


# ---- composing ----------------------------------------------------------------------------------------------------

def test_each_outcome_has_its_own_subject_naming_the_business() -> None:
    assert make(APPROVE).subject == "Your application for Sharma Traders was approved"
    assert make(MORE).subject == "Sharma Traders: we need more documents for your application"
    assert make(REJECT).subject == "Your application for Sharma Traders was not approved"


def test_the_body_has_the_business_the_outcome_and_the_reason_word_for_word_and_the_footer() -> None:
    letter = make(MORE)

    assert "Sharma Traders" in letter.body_text and MORE.reason in letter.body_text and SETTINGS.footer in letter.body_text
    assert MORE.reason in letter.body_html and SETTINGS.footer in letter.body_html
    assert letter.to_email == "asha@sharmatraders.example" and letter.outcome == "more" and letter.decision_id == "d2" and letter.run == 1


def test_a_request_for_documents_links_to_the_apply_page_and_a_final_outcome_to_the_status_page() -> None:
    assert "https://apply.example/#/intake" in make(MORE).body_text and "https://apply.example/#/intake" in make(MORE).body_html
    for d in (APPROVE, REJECT):
        assert "https://apply.example/#/status" in make(d).body_text and "#/intake" not in make(d).body_text + make(d).body_html


def test_approved_and_rejected_applicants_are_told_what_it_means_and_what_to_do() -> None:
    approved, rejected = make(APPROVE), make(REJECT)

    assert "What to do next:" in approved.body_text and "<li>Keep the originals" in approved.body_html
    assert "What you can do:" in rejected.body_text and "start a new application" in rejected.body_text
    assert "What this means" not in make(MORE).body_text


def test_the_reason_is_escaped_in_html_but_unchanged_in_text() -> None:
    odd = replace(MORE, reason="Send <b>two</b> bills & a letter.")

    letter = make(odd)

    assert odd.reason in letter.body_text and "Send &lt;b&gt;two&lt;/b&gt; bills &amp; a letter." in letter.body_html and "<b>two</b>" not in letter.body_html


def test_a_letter_for_a_reopened_decision_says_it_replaces_the_earlier_one() -> None:
    letter = make(REJECT, replaces=StoredLetter("l1", "d1", 2, "2026-12-20T10:00:00+00:00", "approve"))

    assert "replaces our email of 20 December 2026" in letter.body_text and letter.replaces == "l1"
    assert "replaces" not in make(REJECT).body_text.lower()


def test_the_letter_never_names_who_decided_or_how_risky_the_case_was() -> None:
    for d in (APPROVE, MORE, REJECT):
        text = make(d).body_text + make(d).subject + make(d).body_html
        assert "Priya" not in text and "Agent" not in text and "tier" not in text.lower() and "risk" not in text.lower()


# ---- the screen ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Your case is high risk.", "Risk tier: medium", "The similarity was 0.82.", "The check showed a mismatch.", "status needs_review",
    "Intake flag PERSON_NOT_LISTED", "Model flag: looks odd", "business_name_agrees failed", "Verified under R-1", "Analyst note: be careful",
    "score of 0.7",
])
def test_the_screen_catches_internal_detail(text: str) -> None:
    assert screen(text) != []


def test_the_screen_passes_ordinary_wording() -> None:
    assert screen("Thank you for applying. We need a current electricity bill. This is a demo project.") == []


def test_a_setting_that_would_put_internal_detail_in_a_letter_is_refused() -> None:
    bad = replace(SETTINGS, footer="Risk tier: high")

    with pytest.raises(LetterRejected):
        compose_letter(APPROVE, "Sharma Traders", "a@b.example", bad)


def test_the_operators_reason_is_not_screened_because_the_applicant_is_meant_to_read_it() -> None:
    odd = replace(REJECT, reason="Your PAN and GSTIN belong to different businesses, so this is high risk.")

    assert odd.reason in make(odd).body_text


# ---- issuing: written first, once per decision --------------------------------------------------------------------

@dataclass
class MemoryLetters:
    contact: tuple[str, str] = ("Sharma Traders", "asha@sharmatraders.example")
    rows: list[tuple[str, StoredLetter, Letter]] = field(default_factory=list)
    events: list[str] = field(default_factory=list)
    fail_save: bool = False
    errors: list[tuple[str, str | None]] = field(default_factory=list)

    def case_contact(self, case_id: str) -> tuple[str, str]:
        return self.contact

    def previous_letter(self, case_id: str) -> StoredLetter | None:
        return self.rows[-1][1] if self.rows else None

    def save_letter(self, case_id: str, letter: Letter) -> StoredLetter | None:
        if self.fail_save:
            raise RuntimeError("boom")
        if any(s.decision_id == letter.decision_id for _, s, _ in self.rows):
            return None
        stored = StoredLetter(f"l{len(self.rows) + 1}", letter.decision_id, letter.run, f"2026-12-20T10:0{len(self.rows)}:00+00:00", letter.outcome)
        self.rows.append((case_id, stored, letter))
        self.events.append("saved")
        return stored


    def mark_letter(self, letter_id: str, status: str, attempts: int = 0, error: str | None = None) -> None:
        self.events.append(f"marked {status}")
        self.errors.append((status, error))


class RecordingBackend:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.delivered: list[str] = []

    def deliver(self, stored: StoredLetter, letter: Letter) -> Delivery:
        self.events.append("delivered")
        self.delivered.append(stored.id)
        return Delivery("recorded", 0, None)


def test_the_letter_is_written_to_the_outbox_before_any_delivery_is_tried() -> None:
    store = MemoryLetters()
    backend = RecordingBackend(store.events)

    issue_letter(store, "c1", APPROVE, SETTINGS, backend)

    assert store.events == ["saved", "delivered", "marked recorded"] and store.rows[0][2].subject.startswith("Your application for")


def test_the_same_decision_never_gets_a_second_letter() -> None:
    store = MemoryLetters()
    backend = RecordingBackend(store.events)

    first = issue_letter(store, "c1", APPROVE, SETTINGS, backend)
    again = issue_letter(store, "c1", APPROVE, SETTINGS, backend)

    assert first is not None and again is None and len(store.rows) == 1 and len(backend.delivered) == 1


def test_a_later_decision_on_the_same_run_replaces_and_a_decision_on_a_new_run_does_not() -> None:
    store = MemoryLetters()
    backend = RecordingBackend(store.events)
    issue_letter(store, "c1", replace(MORE, id="a", run=1), SETTINGS, backend)

    issue_letter(store, "c1", replace(REJECT, id="b", run=1), SETTINGS, backend)  # reopened: same run
    issue_letter(store, "c1", replace(APPROVE, id="c", run=2), SETTINGS, backend)  # the next run: a fresh letter

    assert store.rows[1][2].replaces == "l1" and "replaces our email" in store.rows[1][2].body_text
    assert store.rows[2][2].replaces is None


def test_a_decision_without_an_id_gets_no_letter_and_no_error() -> None:
    assert issue_letter(MemoryLetters(), "c1", replace(APPROVE, id=""), SETTINGS, RecordingBackend([])) is None


def test_a_case_with_no_valid_address_gets_a_failed_letter_row_so_operators_can_see_why_no_email_went() -> None:
    store = MemoryLetters(contact=("Sharma Traders", ""))
    backend = RecordingBackend(store.events)

    stored = issue_letter(store, "c1", APPROVE, SETTINGS, backend)

    assert stored is not None and stored.status == "failed" and backend.delivered == []
    letter = store.rows[0][2]
    assert letter.to_email == "(no address)" and "not written" in letter.subject and letter.body_text == "" and "marked failed" in store.events


def test_settings_that_put_internal_wording_in_every_letter_leave_a_failed_row_naming_the_reason_not_silence() -> None:
    store = MemoryLetters()
    backend = RecordingBackend(store.events)

    stored = issue_letter(store, "c1", APPROVE, replace(SETTINGS, footer="Risk tier: high"), backend)

    assert stored is not None and stored.status == "failed" and backend.delivered == []
    assert store.rows[0][2].wording_note == "LETTER_REJECTED" and store.errors == [("failed", "LETTER_REJECTED")]


def test_issuing_never_logs_the_address_the_business_or_the_text(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    store = MemoryLetters()

    issue_letter(store, "c1", MORE, SETTINGS, RecordingBackend(store.events))

    assert "sharmatraders" not in caplog.text and "Sharma" not in caplog.text and "electricity" not in caplog.text


def test_a_delivery_that_fails_leaves_the_letter_waiting_in_the_outbox_and_raises_nothing(caplog: pytest.LogCaptureFixture) -> None:
    class Broken:
        def deliver(self, stored: StoredLetter, letter: Letter) -> Delivery:
            raise RuntimeError("mail server down")

    store = MemoryLetters()

    stored = issue_letter(store, "c1", APPROVE, SETTINGS, Broken())

    assert stored is not None and stored.status == "sending" and len(store.rows) == 1 and "marked" not in " ".join(store.events)
    assert "LETTER_DELIVERY_FAILED RuntimeError" in caplog.text and "sharmatraders" not in caplog.text


def test_a_skipped_letter_logs_only_a_code_never_the_business_or_the_address(caplog: pytest.LogCaptureFixture) -> None:
    issue_letter(MemoryLetters(contact=("Sharma Traders", "not-an-address")), "c1", APPROVE, SETTINGS, RecordingBackend([]))

    assert "LETTER_SKIPPED NO_ADDRESS" in caplog.text and "Sharma" not in caplog.text and "not-an-address" not in caplog.text


def test_with_no_footer_set_the_email_has_no_footer_line_and_no_divider() -> None:
    assert LetterSettings.from_env({}).footer == ""
    letter = compose_letter(MORE, "Sharma Traders", "asha@sharmatraders.example", replace(SETTINGS, footer=""))

    assert "--" not in letter.body_text and "<hr>" not in letter.body_html
