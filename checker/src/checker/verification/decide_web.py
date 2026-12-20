"""The router behind /api/decide: sign-in, analyst role, then `operator_decide`. Pure, like the other routers."""

import dataclasses
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from ..intake.service import ServiceError
import logging
import os

from .decisions import DecisionError, DecisionStore, operator_decide
from .letters import LetterSettings, LetterStore, LetterWords, issue_letter
from .mail import backend_from_env
from .lifecycle import Analyst


logger = logging.getLogger(__name__)


class OperatorStore(DecisionStore, LetterStore, Protocol):
    """What the operators' route needs: Decisions, and the Outbox for their Letters."""


@dataclass(frozen=True)
class DecideDeps:
    analyst_for: Callable[[str], Analyst]  # token -> who, with their role; raises ServiceError(401)
    store: Callable[[], OperatorStore]
    words: Callable[[], LetterWords | None] = lambda: None  # the model that words Letters, when there is one


def run_decide(authorization: str | None, raw_body: bytes, deps: DecideDeps) -> tuple[int, dict[str, Any]]:
    try:
        if not authorization or not authorization.startswith("Bearer "):
            raise ServiceError("please sign in", 401)
        who = deps.analyst_for(authorization.removeprefix("Bearer "))
        if who.role != "analyst":
            raise ServiceError("only an analyst can decide an application", 403)
        try:
            body = json.loads(raw_body or b"{}")
        except ValueError:
            raise ServiceError("the request body must be JSON") from None
        if not isinstance(body, dict) or not all(isinstance(body.get(k), str) and body[k] for k in ("case_id", "decision")) or not isinstance(body.get("run"), int):
            raise ServiceError("case_id, run and decision are required")
        store = deps.store()
        d = operator_decide(store, who, body["case_id"], body["run"], body["decision"], str(body.get("reason") or ""))
        out: dict[str, Any] = {"decision": dataclasses.asdict(d)}
        if d.decision == "more":
            out["new_run"] = store.current_run(body["case_id"])
        try:  # the applicant is told (ADR 0010); a failure here never changes the Decision
            letter_settings = LetterSettings.from_env(os.environ)
            stored = issue_letter(store, body["case_id"], d, letter_settings, backend_from_env(os.environ, letter_settings), deps.words())
            if stored is not None:
                out["letter"] = {"id": stored.id, "state": stored.status}
        except Exception as err:
            logger.error("LETTER_FAILED %s", type(err).__name__)
        return 200, out
    except ServiceError as err:
        return err.http_status, {"error": str(err)}
    except DecisionError as err:
        return 409, {"error": str(err)}
