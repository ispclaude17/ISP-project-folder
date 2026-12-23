"""Letters (ADR 0010): the email an applicant gets about a Decision.

Code builds a Letter from the Decision only. The fixed parts are screened for internal detail; the business name and the
reason are inserted word for word. A Letter is written to the Outbox before any delivery is tried, once per Decision.
"""

import html
import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol

from ..intake.model import DailyCapReached
from .decisions import Decision
from .model import ModelRefused

logger = logging.getLogger(__name__)

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class LetterRejected(Exception):
    """The fixed wording of a Letter contained something internal. Nothing is sent."""


@dataclass(frozen=True)
class LetterSettings:
    from_name: str
    from_address: str
    site_url: str
    footer: str

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> "LetterSettings":
        return cls(
            environ.get("LETTER_FROM_NAME", "Onboarding Checker"), environ.get("LETTER_FROM_ADDRESS", "no-reply@onboarding-checker.example"),
            environ.get("APPLICANT_SITE_URL", "http://localhost:5183"), environ.get("LETTER_FOOTER", ""),
        )


@dataclass(frozen=True)
class Letter:
    decision_id: str
    run: int
    outcome: str  # "approve" | "more" | "reject"
    to_email: str  # as it was when the Decision was recorded
    subject: str
    body_text: str
    body_html: str
    replaces: str | None = None  # the id of the Letter this one replaces
    wording: str = "template"  # "model" when the model worded the opening and closing, else the fixed template
    wording_note: str | None = None  # why the template was used instead of the model: a reason code, never text


@dataclass(frozen=True)
class StoredLetter:
    id: str
    decision_id: str
    run: int
    at: str  # when it was written (ISO time), set by the database
    outcome: str
    status: str = "sending"  # a new Letter is claimed by whoever writes it; then recorded (default backend), sent, or failed


class LetterStore(Protocol):
    def case_contact(self, case_id: str) -> tuple[str, str]: ...  # (business name, contact email)
    def previous_letter(self, case_id: str) -> StoredLetter | None: ...  # the latest Letter for the case
    def save_letter(self, case_id: str, letter: Letter) -> StoredLetter | None: ...  # None when this Decision already has one
    def mark_letter(self, letter_id: str, status: str, attempts: int = 0, error: str | None = None) -> None: ...


@dataclass(frozen=True)
class Delivery:
    status: str  # "recorded" | "sent" | "failed"
    attempts: int = 1
    error: str | None = None  # a reason code (an exception type), never an address or any text


class Backend(Protocol):
    def deliver(self, stored: StoredLetter, letter: Letter) -> Delivery: ...


class OutboxBackend:
    """The default: the Letter is only recorded and shown to operators. Nothing leaves the machine."""

    def deliver(self, stored: StoredLetter, letter: Letter) -> Delivery:
        return Delivery("recorded", 0, None)


# ---- the screen ---------------------------------------------------------------------------------------------------

_FORBIDDEN = [
    (r"\brisk\b", "risk"), (r"\btiers?\b", "tier"), (r"similarity", "similarity"), (r"mismatch", "check result"), (r"needs[_ ]review", "check result"),
    (r"\bflags?\b", "flag"), (r"\bscores?\b", "score"), (r"\bR-\d+\b", "rule"), (r"\b[a-z]+(?:_[a-z]+)+\b", "check id"),
    (r"analyst'?s? notes?", "analyst note"), (r"verified under", "rule"), (r"\bintake\b", "internal step"),
]


def screen(text: str) -> list[str]:
    """What is wrong with this wording: the names of the kinds of internal detail found, never the text itself."""
    return sorted({kind for pattern, kind in _FORBIDDEN if re.search(pattern, text, re.IGNORECASE)})


# ---- the model's wording ------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Wording:
    opening: str
    closing: str


class LetterWords(Protocol):
    def word(self, outcome: str) -> Wording: ...  # sees only the outcome: "approve", "more" or "reject"


_CONTRADICTS = {
    "approve": r"not approve|reject|declin|cannot|unable|sorry|unfortunately|need (?:more|further)|missing",
    "more": r"\bapproved\b|congratulat|reject|not approve|declin",
    "reject": r"\bapproved\b|congratulat|pleased to|good news|welcome",
}


def check_wording(w: Wording, outcome: str, business: str, reason: str) -> list[str]:
    """What is wrong with the model's wording: kinds of problem, never the text. Empty means it may be used."""
    text = f"{w.opening} {w.closing}"
    low = text.lower()
    bad = set(screen(text))
    if not w.opening.strip() or not w.closing.strip():
        bad.add("empty")
    if len(w.opening) > 240 or len(w.closing) > 160:
        bad.add("too long")
    if re.search(r"[\r\n]|\\n", text):
        bad.add("not one short passage")
    if re.search(r"\d", text):
        bad.add("a number")
    if re.search(r"https?://|www\.|@", text):
        bad.add("a link or address")
    if re.search(r"[<>]", text):
        bad.add("markup")
    if business.strip() and business.strip().lower() in low:
        bad.add("the business name")
    r = reason.strip().lower()
    # A one or two word note such as "Approved" is ordinary English that a good opening uses anyway, so only a phrase counts.
    if len(r.split()) >= 3 and r[:25] in low:
        bad.add("the reason")
    if re.search(_CONTRADICTS.get(outcome, "$^"), low):
        bad.add("contradicts the outcome")
    return sorted(bad)


def _model_wording(words: LetterWords | None, d: Decision, business: str) -> tuple[Wording | None, str | None]:
    """The model's wording if it is usable, else None and a reason code. A failing model never stops the Letter."""
    if words is None:
        return None, None
    try:
        got = words.word(d.decision)
    except DailyCapReached:
        return None, "DAILY_CAP"
    except ModelRefused:
        return None, "MODEL_REFUSED"
    except TimeoutError:
        return None, "MODEL_TIMEOUT"
    except Exception:
        return None, "MODEL_ERROR"
    if check_wording(got, d.decision, business, d.reason):
        return None, "MODEL_REJECTED"
    return got, None


# ---- composing ----------------------------------------------------------------------------------------------------

def _date(iso: str) -> str:
    d = datetime.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B %Y')}"


# What an approved or rejected applicant is told beyond the outcome. Fixed wording: the model never writes these, and
# nothing here depends on the application. A request for documents needs none: its reason already says what to do.
_SECTIONS: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "approve": (
        ("What this means", ("We have accepted your documents and business details, and your application for a business current account is approved.",)),
        ("What to do next", (
            "Keep the originals of the documents you uploaded ready, as they may be asked for when the account is opened.",
            "Tell us before then if your business name, address, partners or directors change.",
            "Never share a password, PIN or one-time code by email or phone. We will not ask for them.",
        )),
    ),
    "reject": (
        ("What this means", ("We are not able to open a business current account on the basis of this application.",)),
        ("What you can do", (
            "Check that the names, addresses and numbers on your documents are current, match each other and match the official records.",
            "If something is out of date or wrong, have it corrected by the office that issued it.",
            "You are welcome to start a new application once that is done.",
            "If you think we have made a mistake, visit your branch with your original documents.",
        )),
    ),
    "more": (),
}


def compose_letter(d: Decision, business: str, to_email: str, s: LetterSettings, replaces: StoredLetter | None = None,
                   wording: Wording | None = None, wording_note: str | None = None) -> Letter:
    subject = {
        "approve": f"Your application for {business} was approved",
        "more": f"{business}: we need more documents for your application",
        "reject": f"Your application for {business} was not approved",
    }[d.decision]
    opening = {
        "approve": "Good news: your application has been approved.",
        "more": "We have looked at your application and we need a little more from you before we can go further.",
        "reject": "We have looked at your application and we are sorry to say that we cannot approve it.",
    }[d.decision]
    closing = "Thank you for your patience."
    if wording is not None:  # already checked by `check_wording`; the facts stay in their fixed places below
        opening, closing = wording.opening, wording.closing
    lead = {"approve": "A note from us:", "more": "What we need:", "reject": "The reason:"}[d.decision]
    link = f"{s.site_url.rstrip('/')}/#/{'intake' if d.decision == 'more' else 'status'}"
    link_line = ("Please log in and upload what is asked for here, then hand your application over again: " if d.decision == "more"
                 else "You can see the status of your application at any time here: ")
    sections = _SECTIONS[d.decision]
    replaced = f"This replaces our email of {_date(replaces.at)} about this application." if replaces else ""
    fixed = [subject.replace(business, "X"), opening, lead, link_line, replaced, closing, s.footer]
    fixed += [text for heading, lines in sections for text in (heading, *lines)]
    problems = screen(" ".join(p for p in fixed if p))
    if problems:
        raise LetterRejected("the fixed wording contains internal detail: " + ", ".join(problems))
    section_text = [heading + ":\n" + "\n".join(f"- {line}" if len(lines) > 1 else line for line in lines) for heading, lines in sections]
    text_parts = [f"Application: {business}", replaced, opening, f"{lead} {d.reason}", *section_text, f"{link_line}{link}".strip(), closing,
                  "--" if s.footer else "", s.footer]
    esc = html.escape
    section_html = [f"<p><b>{esc(heading)}</b></p>" + (f"<ul>{''.join(f'<li>{esc(x)}</li>' for x in lines)}</ul>" if len(lines) > 1 else f"<p>{esc(lines[0])}</p>")
                    for heading, lines in sections]
    html_parts = [f"<p><b>Application:</b> {esc(business)}</p>", f"<p>{esc(replaced)}</p>" if replaced else "", f"<p>{esc(opening)}</p>",
                  f"<p><b>{esc(lead)}</b> {esc(d.reason)}</p>", *section_html,
                  f'<p>{esc(link_line)}<a href="{esc(link)}">{esc(link)}</a></p>', f"<p>{esc(closing)}</p>",
                  f"<hr><p><small>{esc(s.footer)}</small></p>" if s.footer else ""]
    return Letter(d.id, d.run, d.decision, to_email, subject, "\n\n".join(p for p in text_parts if p), "\n".join(p for p in html_parts if p),
                  replaces.id if replaces else None, "model" if wording is not None else "template", wording_note)


def _failed_row(store: LetterStore, case_id: str, d: Decision, to: str, code: str) -> StoredLetter | None:
    """No email can go for this Decision. Record that as a failed Letter so operators see why, instead of nothing."""
    row = Letter(d.id, d.run, d.decision, to, "(email not written: see the reason in the state)", "", "", None, "template", code)
    stored = store.save_letter(case_id, row)
    if stored is None:
        return None
    store.mark_letter(stored.id, "failed", 0, code)
    return replace(stored, status="failed")


def issue_letter(store: LetterStore, case_id: str, d: Decision, s: LetterSettings, backend: Backend, words: LetterWords | None = None) -> StoredLetter | None:
    """Write the Letter for this Decision to the Outbox, then try to deliver it. None when there is nothing to do or it already exists."""
    if not d.id:
        return None
    business, email = store.case_contact(case_id)
    if not _EMAIL.fullmatch(email.strip()):
        logger.error("LETTER_SKIPPED NO_ADDRESS")
        return _failed_row(store, case_id, d, "(no address)", "NO_ADDRESS")
    previous = store.previous_letter(case_id)
    wording, note = _model_wording(words, d, business)
    try:
        letter = compose_letter(d, business, email.strip(), s, previous if previous and previous.run == d.run else None, wording, note)
    except LetterRejected:
        logger.error("LETTER_REJECTED SETTINGS")
        return _failed_row(store, case_id, d, email.strip(), "LETTER_REJECTED")
    stored = store.save_letter(case_id, letter)
    if stored is None:
        return None
    try:
        delivery = backend.deliver(stored, letter)
        store.mark_letter(stored.id, delivery.status, delivery.attempts, delivery.error)
        return replace(stored, status=delivery.status)
    except Exception as err:
        logger.error("LETTER_DELIVERY_FAILED %s", type(err).__name__)  # the Letter stays in the Outbox, waiting
        return stored
