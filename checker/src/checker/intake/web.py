"""The request router behind the Vercel functions. Pure: parse, check the sign-in, call the service, map errors."""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .model import DailyCapReached, Model
from .ocr import OcrEngine
from ..verification import Registry
from ..verification.model import VerificationModel
from ..verification.rules import RuleSet
from ..verification.decide_web import DecideDeps
from ..verification.letters import LetterWords
from ..verification.letters_web import LettersDeps
from ..verification.rules_web import RulesDeps
from .llm import has_key
from .service import ServiceError, Store, handle_sort, handle_status, handle_submit, handle_upload


@dataclass(frozen=True)
class Deps:
    verify: Callable[[str], str]  # token -> user id, or raises ServiceError(401)
    store_for: Callable[[str], Store]
    model: Model
    ocr: OcrEngine | None
    registry: Registry
    flagger: VerificationModel | None = None
    letter_words: LetterWords | None = None
    rules: Callable[[], RuleSet] = RuleSet


def _body(raw: bytes) -> dict[str, Any]:
    try:
        data = json.loads(raw)
    except ValueError:
        raise ServiceError("the request body must be JSON") from None
    if not isinstance(data, dict) or not isinstance(data.get("case_id"), str) or not data["case_id"]:
        raise ServiceError("case_id is required")
    return data


def _text(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise ServiceError(f"{key} is required")
    return value


def run(action: str, authorization: str | None, raw_body: bytes, deps: Deps) -> tuple[int, dict[str, Any]]:
    try:
        if not authorization or not authorization.startswith("Bearer "):
            raise ServiceError("please sign in", 401)
        token = authorization.removeprefix("Bearer ")
        deps.verify(token)
        if action not in {"upload", "status", "submit"}:
            raise ServiceError("not found", 404)
        data = _body(raw_body)
        store = deps.store_for(token)
        case_id: str = data["case_id"]
        if action == "status":
            return 200, handle_status(store, case_id)
        if action == "submit":
            return 200, handle_submit(store, case_id, deps.registry, model=deps.flagger, rules=deps.rules(), words=deps.letter_words)
        path = _text(data, "file_path")
        if not path.startswith(f"{case_id}/"):
            raise ServiceError("the file must be in this case's folder")
        slot = data.get("slot")
        if slot in (None, ""):  # no label: the sorter places the file by what it says it is (ADR 0011)
            return 200, handle_sort(store, deps.model, deps.ocr, case_id, path, _text(data, "file_name"))
        out = handle_upload(store, deps.model, deps.ocr, case_id, _text(data, "slot"), path, _text(data, "file_name"))
        return 200, out
    except ServiceError as err:
        return err.http_status, {"error": str(err)}
    except DailyCapReached:
        return 429, {"error": "The reader has reached its limit for today. Please try again tomorrow."}


def deps_from_env() -> Deps:
    """Wire the real thing. Keys come from the environment only (set in the Vercel project, never in a file)."""
    import httpx

    from ..verification import DownRegistry
    from ..verification.anthropic_flagger import AnthropicFlagger
    from ..verification.anthropic_words import AnthropicWords
    from ..verification.lifecycle import RuleBook
    from ..verification.supabase_rules import SupabaseRuleRepo
    from .anthropic_model import AnthropicModel
    from .demo_reader import LabelledLineModel
    from .ocr import RapidOcrEngine
    from .supabase_store import SupabaseCounter, SupabaseRegistry, SupabaseStore, verify_user

    url, anon, service = os.environ["SUPABASE_URL"], os.environ["SUPABASE_ANON_KEY"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    http = httpx.Client(timeout=30)
    registry: Registry = SupabaseRegistry(url, service, client=http)
    down = {s.strip() for s in os.environ.get("VERIFICATION_DEMO_DOWN_SOURCE", "").split(",") if s.strip()}
    if down:  # demo switch: show source_unavailable live
        registry = DownRegistry(registry, down)
    live = has_key()
    return Deps(
        verify=lambda jwt: verify_user(url, anon, jwt, client=http),
        store_for=lambda jwt: SupabaseStore(url, anon, service, jwt, client=http),
        model=AnthropicModel.from_env(counter=SupabaseCounter(url, service, client=http)) if live else LabelledLineModel(),
        ocr=RapidOcrEngine(),
        registry=registry,
        rules=lambda: RuleBook(SupabaseRuleRepo(url, service, client=http)).current(),
        flagger=AnthropicFlagger.from_env(counter=SupabaseCounter(url, service, client=http, rpc="verification_take_call")) if live else None,
        letter_words=AnthropicWords.from_env(counter=SupabaseCounter(url, service, client=http, rpc="letter_take_call")) if live else None,
    )


def rules_deps_from_env() -> RulesDeps:
    """Wire the rules screens' API. Staff-only: the role is read from the staff table, never from the browser."""
    import httpx

    from ..verification.anthropic_proposer import AnthropicProposer
    from ..verification.heuristic_proposer import HeuristicProposer
    from ..verification.lifecycle import RuleBook
    from ..verification.anthropic_flagger import AnthropicFlagger
    from ..verification.anthropic_words import AnthropicWords
    from ..verification.supabase_rules import SupabaseRuleRepo, analyst_for, load_stored_runs, load_waiting_runs
    from .service import recheck_waiting
    from .supabase_store import ServiceStore, SupabaseCounter, SupabaseRegistry

    url, anon, service = os.environ["SUPABASE_URL"], os.environ["SUPABASE_ANON_KEY"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    http = httpx.Client(timeout=30)
    def recheck() -> dict[str, Any]:
        live = has_key()
        return recheck_waiting(
            ServiceStore(url, service, http), load_waiting_runs(url, service, http), SupabaseRegistry(url, service, client=http),
            AnthropicFlagger.from_env(counter=SupabaseCounter(url, service, client=http, rpc="verification_take_call")) if live else None,
            RuleBook(SupabaseRuleRepo(url, service, client=http)).current(),
            AnthropicWords.from_env(counter=SupabaseCounter(url, service, client=http, rpc="letter_take_call")) if live else None,
        )

    return RulesDeps(
        recheck=recheck,
        analyst_for=lambda token: analyst_for(url, anon, service, token, http),
        book=lambda: RuleBook(SupabaseRuleRepo(url, service, client=http)),
        stored_runs=lambda: load_stored_runs(url, service, http),
        proposer=(AnthropicProposer.from_env(counter=SupabaseCounter(url, service, client=http, rpc="verification_take_call")) if has_key()
                  else HeuristicProposer()),
    )


def decide_deps_from_env() -> DecideDeps:
    """Wire the operators' decision API. Staff-only: the role is read from the staff table."""
    import httpx

    from ..verification.supabase_rules import analyst_for
    from .supabase_store import SupabaseDecisions

    url, anon, service = os.environ["SUPABASE_URL"], os.environ["SUPABASE_ANON_KEY"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    http = httpx.Client(timeout=30)
    from ..verification.anthropic_words import AnthropicWords
    from .supabase_store import SupabaseCounter

    return DecideDeps(analyst_for=lambda token: analyst_for(url, anon, service, token, http), store=lambda: SupabaseDecisions(url, service, http),
                      words=lambda: AnthropicWords.from_env(counter=SupabaseCounter(url, service, client=http, rpc="letter_take_call")) if has_key() else None)


def letters_deps_from_env() -> LettersDeps:
    """Wire the operators' resend and flush API. Staff-only; the mail backend is the Outbox unless SMTP settings are present."""
    import httpx

    from ..verification.letters import LetterSettings
    from ..verification.mail import backend_from_env
    from ..verification.supabase_rules import analyst_for
    from .supabase_store import SupabaseDecisions

    url, anon, service = os.environ["SUPABASE_URL"], os.environ["SUPABASE_ANON_KEY"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    http = httpx.Client(timeout=30)
    return LettersDeps(
        analyst_for=lambda token: analyst_for(url, anon, service, token, http), store=lambda: SupabaseDecisions(url, service, http),
        backend=lambda: backend_from_env(os.environ, LetterSettings.from_env(os.environ)),
    )
