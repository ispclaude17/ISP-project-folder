"""The router behind /api/letters: sign-in, analyst role, then resend or flush. Pure, like the other routers."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..intake.service import ServiceError
from .letters import Backend
from .lifecycle import Analyst
from .mail import OutboxStore, flush_letters, send_letter


@dataclass(frozen=True)
class LettersDeps:
    analyst_for: Callable[[str], Analyst]  # token -> who, with their role; raises ServiceError(401)
    store: Callable[[], OutboxStore]
    backend: Callable[[], Backend]


def run_letters(action: str, authorization: str | None, raw_body: bytes, deps: LettersDeps) -> tuple[int, dict[str, Any]]:
    try:
        if not authorization or not authorization.startswith("Bearer "):
            raise ServiceError("please sign in", 401)
        who = deps.analyst_for(authorization.removeprefix("Bearer "))
        if action not in {"resend", "flush"}:
            raise ServiceError("not found", 404)
        if who.role != "analyst":
            raise ServiceError("only an analyst can send emails again", 403)
        try:
            body = json.loads(raw_body or b"{}")
        except ValueError:
            raise ServiceError("the request body must be JSON") from None
        if not isinstance(body, dict):
            raise ServiceError("the request body must be JSON")
        store, backend = deps.store(), deps.backend()
        if action == "flush":
            done = flush_letters(store, backend)
            return 200, {"picked_up": len(done), "sent": sum(s.status == "sent" for s in done), "failed": sum(s.status == "failed" for s in done)}
        letter_id = body.get("letter_id")
        if not isinstance(letter_id, str) or not letter_id:
            raise ServiceError("letter_id is required")
        stored = send_letter(store, letter_id, backend, resend=True)
        if stored is None:
            raise ServiceError("this email is being sent right now, or does not exist", 409)
        return 200, {"letter": {"id": stored.id, "state": stored.status}}
    except ServiceError as err:
        return err.http_status, {"error": str(err)}
