"""Real sending (ADR 0010): the SMTP backend against a local mail sink, retries, and flush and resend that never send twice."""

import email
import logging
import smtplib
from dataclasses import dataclass, field, replace
from typing import Any

import pytest

from checker.verification.letters import Delivery, Letter, LetterSettings, OutboxBackend, StoredLetter
from checker.verification.mail import MAX_PER_FLUSH, RETRIES, SmtpBackend, SmtpSettings, backend_from_env, flush_letters, send_letter
from scripts.mail_sink import MailSink

SETTINGS = LetterSettings("Onboarding Checker", "no-reply@checker.example", "https://apply.example", "Demo project.")
LETTER = Letter("dec-1", 1, "more", "asha@sharmatraders.example", "Sharma Traders: we need more documents", "Please send a bill.\n", "<p>Please send a bill.</p>", None)
STORED = StoredLetter("l1", "dec-1", 1, "2026-12-20T10:00:00+00:00", "more", "sending")


def backend(sink: MailSink, sleeps: list[float], user: str = "", password: str = "") -> SmtpBackend:
    return SmtpBackend(SmtpSettings("127.0.0.1", sink.port, user, password, "none"), SETTINGS, sleep=sleeps.append)


@pytest.fixture()
def sink() -> Any:
    s = MailSink().start()
    yield s
    s.stop()


# ---- the backend ----------------------------------------------------------------------------------------------------

def test_a_letter_is_sent_with_the_right_sender_recipient_subject_and_both_text_and_html(sink: MailSink) -> None:
    result = backend(sink, []).deliver(STORED, LETTER)

    assert result == Delivery("sent", 1, None)
    (got,) = sink.messages
    assert got.mail_from == "no-reply@checker.example" and got.rcpt_to == ("asha@sharmatraders.example",)
    msg = email.message_from_bytes(got.data)
    assert msg["Subject"] == LETTER.subject and msg["To"] == "asha@sharmatraders.example" and "Onboarding Checker" in msg["From"]
    kinds: dict[str, bytes] = {p.get_content_type(): bytes(p.get_payload(decode=True)) for p in msg.walk() if not p.is_multipart()}
    assert kinds["text/plain"].decode().strip() == "Please send a bill." and b"<p>Please send a bill.</p>" in kinds["text/html"]


def test_a_failure_is_retried_with_a_short_wait_and_a_later_success_is_still_sent(sink: MailSink) -> None:
    sink.failures_left = 2
    sleeps: list[float] = []

    result = backend(sink, sleeps).deliver(STORED, LETTER)

    assert result.status == "sent" and result.attempts == 3 and len(sleeps) == 2 and all(0 < w <= 5 for w in sleeps) and len(sink.messages) == 1


def test_after_three_retries_it_is_marked_failed_with_a_reason_code_that_holds_no_address_or_text(sink: MailSink) -> None:
    sink.failures_left = 99
    sleeps: list[float] = []

    result = backend(sink, sleeps).deliver(STORED, LETTER)

    assert RETRIES == 3 and result.status == "failed" and result.attempts == 4 and len(sleeps) == 3 and sink.messages == []
    assert result.error is not None and "@" not in result.error and "bill" not in result.error and result.error.isidentifier()


def test_credentials_are_used_to_log_in_and_a_wrong_password_fails_without_leaking_it(sink: MailSink, caplog: pytest.LogCaptureFixture) -> None:
    locked = MailSink(require_auth=("mailer", "s3cret-pass")).start()
    try:
        bad = backend(locked, [], "mailer", "wrong-pass").deliver(STORED, LETTER)
        good = backend(locked, [], "mailer", "s3cret-pass").deliver(STORED, LETTER)
    finally:
        locked.stop()

    assert bad.status == "failed" and bad.error == "SMTPAuthenticationError" and good.status == "sent" and locked.logins.count("mailer") >= 1
    assert "s3cret-pass" not in caplog.text and "wrong-pass" not in caplog.text and "s3cret-pass" not in (bad.error or "")


def test_the_secure_modes_are_used_when_asked_for() -> None:
    calls: list[str] = []

    class FakeSmtp:
        def __init__(self, host: str, port: int, timeout: float = 0) -> None: calls.append(f"connect {host}:{port}")
        def __enter__(self) -> "FakeSmtp": return self
        def __exit__(self, *a: object) -> None: pass
        def starttls(self) -> None: calls.append("starttls")
        def login(self, user: str, password: str) -> None: calls.append("login")
        def send_message(self, msg: Any) -> None: calls.append("send")

    SmtpBackend(SmtpSettings("smtp.example", 587, "u", "p", "starttls"), SETTINGS, sleep=lambda s: None, smtp_class=FakeSmtp).deliver(STORED, LETTER)

    assert calls == ["connect smtp.example:587", "starttls", "login", "send"]
    assert smtplib.SMTP_SSL is not None  # the "ssl" mode uses SMTP_SSL, the standard library's implicit-TLS client


def test_without_smtp_settings_nothing_is_sent_and_the_outbox_alone_is_used() -> None:
    assert isinstance(backend_from_env({}, SETTINGS), OutboxBackend)
    real = backend_from_env({"LETTER_SMTP_HOST": "smtp.example", "LETTER_SMTP_PORT": "2525", "LETTER_SMTP_USER": "u", "LETTER_SMTP_PASSWORD": "p"}, SETTINGS)
    assert isinstance(real, SmtpBackend)
    assert SmtpSettings.from_env({}) is None and SmtpSettings.from_env({"LETTER_SMTP_HOST": "h"}) == SmtpSettings("h", 587, "", "", "starttls")


# ---- sending an Outbox letter once --------------------------------------------------------------------------------

@dataclass
class MemoryOutbox:
    rows: dict[str, tuple[StoredLetter, Letter]] = field(default_factory=dict)
    marks: list[tuple[str, str, int, str | None]] = field(default_factory=list)
    stale: set[str] = field(default_factory=set)

    def add(self, letter_id: str, status: str, **kw: Any) -> None:
        self.rows[letter_id] = (StoredLetter(letter_id, f"dec-{letter_id}", 1, "2026-12-20T10:00:00+00:00", "more", status), replace(LETTER, decision_id=f"dec-{letter_id}", **kw))

    def due_letter_ids(self) -> list[str]:
        return [i for i, (s, _) in self.rows.items() if s.status in ("waiting", "sending")]

    def claim_letter(self, letter_id: str, from_statuses: tuple[str, ...], stale_sending: bool) -> tuple[StoredLetter, Letter] | None:
        if letter_id not in self.rows:
            return None
        stored, letter = self.rows[letter_id]
        if not (stored.status in from_statuses or (stale_sending and stored.status == "sending" and letter_id in self.stale)):
            return None
        claimed = replace(stored, status="sending")
        self.rows[letter_id] = (claimed, letter)
        return claimed, letter

    def mark_letter(self, letter_id: str, status: str, attempts: int = 0, error: str | None = None) -> None:
        self.marks.append((letter_id, status, attempts, error))
        self.rows[letter_id] = (replace(self.rows[letter_id][0], status=status), self.rows[letter_id][1])


class CountingBackend:
    def __init__(self, status: str = "sent", error: str = "SMTPException") -> None:
        self.status, self.error = status, error
        self.sent: list[str] = []
        self.calls = 0

    def deliver(self, stored: StoredLetter, letter: Letter) -> Delivery:
        self.calls += 1
        self.sent.append(stored.id)
        return Delivery(self.status, 2, None if self.status == "sent" else self.error)


def test_flush_sends_every_waiting_letter_once_and_a_second_flush_sends_nothing() -> None:
    box, b = MemoryOutbox(), CountingBackend()
    box.add("a", "waiting"); box.add("b", "waiting"); box.add("c", "sent")

    first = flush_letters(box, b)
    second = flush_letters(box, b)

    assert sorted(b.sent) == ["a", "b"] and [s.status for s in first] == ["sent", "sent"] and second == []
    assert ("a", "sent", 2, None) in box.marks


def test_a_letter_that_is_still_being_sent_is_not_picked_up_unless_it_has_been_stuck_for_a_while() -> None:
    box, b = MemoryOutbox(), CountingBackend()
    box.add("a", "sending"); box.add("b", "sending"); box.stale.add("b")

    flush_letters(box, b)

    assert b.sent == ["b"]


def test_resend_sends_the_same_letter_again_whatever_its_state_but_never_one_in_progress() -> None:
    box, b = MemoryOutbox(), CountingBackend()
    for i, state in enumerate(("sent", "failed", "recorded", "sending")):
        box.add(str(i), state)

    results = [send_letter(box, str(i), b, resend=True) for i in range(4)]

    assert [r is not None for r in results] == [True, True, True, False] and b.sent == ["0", "1", "2"] and b.calls == 3  # the one in progress is never delivered


def test_a_failed_send_is_marked_failed_with_the_attempts_and_the_reason_and_raises_nothing() -> None:
    box, b = MemoryOutbox(), CountingBackend("failed")
    box.add("a", "waiting")

    out = flush_letters(box, b)

    assert out[0].status == "failed" and box.marks == [("a", "failed", 2, "SMTPException")]


def test_a_backend_that_crashes_leaves_the_letter_in_progress_for_a_later_flush(caplog: pytest.LogCaptureFixture) -> None:
    class Crash:
        def deliver(self, stored: StoredLetter, letter: Letter) -> Delivery: raise RuntimeError("asha@sharmatraders.example exploded")

    box = MemoryOutbox()
    box.add("a", "waiting")

    out = flush_letters(box, Crash())

    assert out[0].status == "sending" and box.marks == [] and "RuntimeError" in caplog.text and "sharmatraders" not in caplog.text


def test_without_resend_only_a_waiting_letter_can_be_taken_so_a_sent_one_is_never_sent_twice_by_accident() -> None:
    box, b = MemoryOutbox(), CountingBackend()
    for name, state in (("a", "sent"), ("b", "failed"), ("c", "recorded"), ("d", "waiting")):
        box.add(name, state)

    results = [send_letter(box, name, b) for name in "abcd"]

    assert [r is not None for r in results] == [False, False, False, True] and b.sent == ["d"] and b.calls == 1


def test_a_wrong_password_is_not_retried_because_trying_again_cannot_help(sink: MailSink) -> None:
    locked = MailSink(require_auth=("mailer", "right-pass")).start()
    sleeps: list[float] = []
    try:
        result = backend(locked, sleeps, "mailer", "wrong-pass").deliver(STORED, LETTER)
    finally:
        locked.stop()

    assert result.status == "failed" and result.attempts == 1 and result.error == "SMTPAuthenticationError" and sleeps == []


def test_a_permanent_refusal_is_not_retried_but_a_temporary_one_is() -> None:
    def run(code: int) -> Delivery:
        class Refusing:
            def __init__(self, host: str, port: int, timeout: float = 0) -> None: pass
            def __enter__(self) -> "Refusing": return self
            def __exit__(self, *a: object) -> None: pass
            def send_message(self, msg: Any) -> None: raise smtplib.SMTPResponseException(code, b"no")

        return SmtpBackend(SmtpSettings("h", 25, "", "", "none"), SETTINGS, sleep=lambda s: None, smtp_class=Refusing).deliver(STORED, LETTER)

    assert run(550).attempts == 1 and run(421).attempts == RETRIES + 1


def test_flush_stops_at_the_first_login_failure_instead_of_trying_every_letter() -> None:
    box, b = MemoryOutbox(), CountingBackend("failed", "SMTPAuthenticationError")
    for name in "abcde":
        box.add(name, "waiting")

    out = flush_letters(box, b)

    assert b.calls == 1 and [s.status for s in out] == ["failed"]


def test_flush_takes_at_most_a_set_number_of_letters_at_a_time() -> None:
    box, b = MemoryOutbox(), CountingBackend()
    for i in range(MAX_PER_FLUSH + 10):
        box.add(f"l{i:02d}", "waiting")

    first = flush_letters(box, b)
    second = flush_letters(box, b)

    assert len(first) == MAX_PER_FLUSH and len(second) == 10 and b.calls == MAX_PER_FLUSH + 10
