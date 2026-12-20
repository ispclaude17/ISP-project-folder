"""Real sending of Letters (ADR 0010): plain SMTP from the owner's settings, retries, and flush and resend that never send twice.

Credentials come only from the environment. Nothing here logs an address, a Letter's text or a password: a failure is
recorded as an exception type and an attempt count.
"""

import logging
import smtplib
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from email.message import EmailMessage
from email.utils import formataddr
from typing import Any, Protocol

from .letters import Backend, Delivery, Letter, LetterSettings, OutboxBackend, StoredLetter

logger = logging.getLogger(__name__)

RETRIES = 3  # after the first try, so up to four attempts
WAITS = (0.5, 1.0, 2.0)  # seconds before each retry
MAX_PER_FLUSH = 25  # one request sends at most this many, so it finishes inside a host's time limit; press again for the rest
STOP_BATCH_ON = {"SMTPAuthenticationError"}  # a login failure will fail every Letter the same way, so the batch stops
STALE_SECONDS = 300  # a Letter still "sending" after this long was left behind by a request that died


@dataclass(frozen=True)
class SmtpSettings:
    host: str
    port: int
    user: str
    password: str
    security: str  # "starttls" | "ssl" | "none"

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> "SmtpSettings | None":
        host = environ.get("LETTER_SMTP_HOST", "").strip()
        if not host:
            return None
        return cls(host, int(environ.get("LETTER_SMTP_PORT", "587")), environ.get("LETTER_SMTP_USER", ""), environ.get("LETTER_SMTP_PASSWORD", ""),
                   environ.get("LETTER_SMTP_SECURITY", "starttls"))


class SmtpBackend:
    def __init__(self, smtp: SmtpSettings, letters: LetterSettings, sleep: Callable[[float], None] = time.sleep, smtp_class: Any = smtplib.SMTP) -> None:
        self._smtp, self._letters, self._sleep, self._smtp_class = smtp, letters, sleep, smtp_class

    def _message(self, letter: Letter) -> EmailMessage:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = formataddr((self._letters.from_name, self._letters.from_address)), letter.to_email, letter.subject
        msg.set_content(letter.body_text)
        msg.add_alternative(letter.body_html, subtype="html")
        return msg

    def _send_once(self, msg: EmailMessage) -> None:
        s = self._smtp
        client = smtplib.SMTP_SSL if s.security == "ssl" else self._smtp_class
        with client(s.host, s.port, timeout=15) as conn:
            if s.security == "starttls":
                conn.starttls()
            if s.user:
                conn.login(s.user, s.password)
            conn.send_message(msg)

    def deliver(self, stored: StoredLetter, letter: Letter) -> Delivery:
        msg = self._message(letter)
        error = "UNKNOWN"
        for attempt in range(RETRIES + 1):
            try:
                self._send_once(msg)
                return Delivery("sent", attempt + 1, None)
            except Exception as err:
                error = type(err).__name__
                if _permanent(err):
                    return Delivery("failed", attempt + 1, error)  # trying again cannot help
                if attempt < RETRIES:
                    self._sleep(WAITS[attempt])
        return Delivery("failed", RETRIES + 1, error)


def _permanent(err: Exception) -> bool:
    """A login failure, a 5xx refusal from the server, or a message the mail library will not build: retrying gives the same answer."""
    if isinstance(err, (smtplib.SMTPAuthenticationError, smtplib.SMTPRecipientsRefused, ValueError)):
        return True
    return isinstance(err, smtplib.SMTPResponseException) and 500 <= err.smtp_code < 600


def backend_from_env(environ: Mapping[str, str], letters: LetterSettings) -> Backend:
    smtp = SmtpSettings.from_env(environ)
    return SmtpBackend(smtp, letters) if smtp else OutboxBackend()


class OutboxStore(Protocol):
    def due_letter_ids(self) -> list[str]: ...  # waiting, or still sending (a claim decides if it is stale)
    def claim_letter(self, letter_id: str, from_statuses: tuple[str, ...], stale_sending: bool) -> tuple[StoredLetter, Letter] | None: ...
    def mark_letter(self, letter_id: str, status: str, attempts: int = 0, error: str | None = None) -> None: ...


def _send(store: OutboxStore, letter_id: str, backend: Backend, resend: bool) -> tuple[StoredLetter | None, Delivery | None]:
    """Claim a Letter (atomically, so it cannot be sent twice at once), deliver it, record how it went. None if someone else has it."""
    from_statuses = ("waiting", "recorded", "sent", "failed") if resend else ("waiting",)
    claimed = store.claim_letter(letter_id, from_statuses, True)
    if claimed is None:
        return None, None
    stored, letter = claimed
    try:
        delivery = backend.deliver(stored, letter)
    except Exception as err:
        logger.error("LETTER_DELIVERY_FAILED %s", type(err).__name__)  # stays "sending": a later flush picks it up once stale
        return stored, None
    store.mark_letter(stored.id, delivery.status, delivery.attempts, delivery.error)
    return replace(stored, status=delivery.status), delivery


def send_letter(store: OutboxStore, letter_id: str, backend: Backend, resend: bool = False) -> StoredLetter | None:
    return _send(store, letter_id, backend, resend)[0]


def flush_letters(store: OutboxStore, backend: Backend) -> list[StoredLetter]:
    """Send the Letters that are still waiting (or were left stuck), once each: at most MAX_PER_FLUSH, and none after a login failure."""
    done: list[StoredLetter] = []
    for letter_id in store.due_letter_ids():
        if len(done) >= MAX_PER_FLUSH:
            break
        stored, delivery = _send(store, letter_id, backend, False)
        if stored is None:
            continue
        done.append(stored)
        if delivery is not None and delivery.error in STOP_BATCH_ON:
            break
    return done
