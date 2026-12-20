"""The Letters route: resend and flush are analyst-only, and go through the same one-at-a-time sending as everything else."""

import json
from typing import Any

from checker.intake.service import ServiceError
from checker.verification.letters import Delivery, Letter, StoredLetter
from checker.verification.letters_web import LettersDeps, run_letters
from checker.verification.lifecycle import Analyst

from tests.test_mail import CountingBackend, MemoryOutbox

PEOPLE = {"tok-priya": Analyst("a1", "Priya", "analyst"), "tok-vik": Analyst("v1", "Vik", "viewer")}


def deps(box: MemoryOutbox, backend: Any = None) -> LettersDeps:
    def analyst_for(token: str) -> Analyst:
        if token not in PEOPLE:
            raise ServiceError("please sign in again", 401)
        return PEOPLE[token]

    return LettersDeps(analyst_for, lambda: box, lambda: backend or CountingBackend())


def call(d: LettersDeps, action: str, token: str | None, body: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    return run_letters(action, f"Bearer {token}" if token else None, json.dumps(body or {}).encode(), d)


def test_it_needs_a_sign_in_and_an_analyst_role_for_every_action() -> None:
    box = MemoryOutbox()
    box.add("a", "failed")
    d = deps(box)

    for action in ("resend", "flush"):
        assert call(d, action, None)[0] == 401 and call(d, action, "nobody")[0] == 401 and call(d, action, "tok-vik", {"letter_id": "a"})[0] == 403
    assert box.marks == [] and call(d, "nonsense", "tok-priya")[0] == 404


def test_an_analyst_can_resend_a_letter_and_sees_how_it_went() -> None:
    box, backend = MemoryOutbox(), CountingBackend()
    box.add("a", "failed")

    status, out = call(deps(box, backend), "resend", "tok-priya", {"letter_id": "a"})

    assert status == 200 and out["letter"] == {"id": "a", "state": "sent"} and backend.sent == ["a"]


def test_a_letter_that_is_being_sent_right_now_cannot_be_resent_and_a_missing_one_is_a_bad_request() -> None:
    box = MemoryOutbox()
    box.add("a", "sending")
    d = deps(box)

    assert call(d, "resend", "tok-priya", {"letter_id": "a"})[0] == 409
    assert call(d, "resend", "tok-priya", {})[0] == 400


def test_flush_sends_the_waiting_letters_once_and_reports_the_counts() -> None:
    box, backend = MemoryOutbox(), CountingBackend()
    box.add("a", "waiting"); box.add("b", "waiting"); box.add("c", "sent")
    d = deps(box, backend)

    status, first = call(d, "flush", "tok-priya")
    _, second = call(d, "flush", "tok-priya")

    assert status == 200 and first == {"picked_up": 2, "sent": 2, "failed": 0} and second == {"picked_up": 0, "sent": 0, "failed": 0}
    assert sorted(backend.sent) == ["a", "b"]


def test_a_failing_mail_server_shows_up_as_failed_not_as_an_error_to_the_operator() -> None:
    box, backend = MemoryOutbox(), CountingBackend("failed")
    box.add("a", "waiting")

    status, out = call(deps(box, backend), "flush", "tok-priya")

    assert status == 200 and out == {"picked_up": 1, "sent": 0, "failed": 1}
