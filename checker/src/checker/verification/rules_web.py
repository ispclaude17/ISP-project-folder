"""The router behind /api/rules: sign-in, analyst role, then the rule book. Pure, like intake.web."""

import dataclasses
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..intake.model import DailyCapReached
from ..intake.service import ServiceError
from .lifecycle import Analyst, Replay, RuleBook, RuleError, RuleProposer, StoredRun, as_json


@dataclass(frozen=True)
class RulesDeps:
    analyst_for: Callable[[str], Analyst]  # token -> who, with their role; raises ServiceError(401)
    book: Callable[[], RuleBook]
    stored_runs: Callable[[], list[StoredRun]]
    proposer: RuleProposer
    recheck: Callable[[], dict[str, Any]] = lambda: {"checked": 0, "approved": [], "left": 0}  # waiting applications (ADR 0013)


def _replay(r: Replay) -> dict[str, Any]:
    return {
        "moved": [dataclasses.asdict(i) for i in r.moved], "other_changes": [dataclasses.asdict(i) for i in r.other_changes],
        "planted_total": r.planted_total, "planted_caught": r.planted_caught, "blocked": r.blocked, "reasons": list(r.reasons),
    }


def run_rules(action: str, authorization: str | None, raw_body: bytes, deps: RulesDeps) -> tuple[int, dict[str, Any]]:
    try:
        if not authorization or not authorization.startswith("Bearer "):
            raise ServiceError("please sign in", 401)
        who = deps.analyst_for(authorization.removeprefix("Bearer "))
        if action not in {"suggest", "preview", "approve", "reject", "edit", "switch_off", "recheck"}:
            raise ServiceError("not found", 404)
        if who.role != "analyst":
            raise ServiceError("only an analyst can change rules", 403)
        try:
            body = json.loads(raw_body or b"{}")
        except ValueError:
            raise ServiceError("the request body must be JSON") from None
        if not isinstance(body, dict):
            raise ServiceError("the request body must be JSON")
        if action == "recheck":
            return 200, deps.recheck()
        book = deps.book()
        if action == "suggest":
            book.find_suggestions(deps.stored_runs(), deps.proposer)
            return 200, {"pending": [as_json(r) for r in book.pending()]}
        rule_id = body.get("rule_id")
        if not isinstance(rule_id, str) or rule_id not in {r.id for r in [*book.pending(), *book.rejected(), *book.current().rules]}:
            raise ServiceError("no such rule", 404)
        why = str(body.get("why") or "")
        if action == "preview":
            return 200, _replay(book.preview(rule_id, deps.stored_runs()))
        if action == "approve":
            rule = book.approve(rule_id, who, why, deps.stored_runs())
        elif action == "reject":
            rule = book.reject(rule_id, who, why)
        elif action == "edit":
            kind, btype = body.get("field_kind"), body.get("business_type")
            if kind not in ("name", "address", "either") or not (btype is None or isinstance(btype, str)):
                raise ServiceError("field_kind must be name, address or either")
            rule = book.edit_scope(rule_id, who, kind, btype, why)
        else:
            rule = book.switch_off(rule_id, who, why)
        return 200, {"rule": as_json(rule), "version": book.current().version}
    except ServiceError as err:
        return err.http_status, {"error": str(err)}
    except RuleError as err:
        return 409, {"error": str(err)}
    except DailyCapReached:
        return 429, {"error": "The suggestion model has reached its limit for today."}
