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
from .service import ServiceError, Store, handle_status, handle_submit, handle_upload


@dataclass(frozen=True)
class Deps:
    verify: Callable[[str], str]  # token -> user id, or raises ServiceError(401)
    store_for: Callable[[str], Store]
    model: Model
    ocr: OcrEngine | None
    registry: Registry
    flagger: VerificationModel | None = None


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
            return 200, handle_submit(store, case_id, deps.registry, model=deps.flagger)
        path = _text(data, "file_path")
        if not path.startswith(f"{case_id}/"):
            raise ServiceError("the file must be in this case's folder")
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
    from .anthropic_model import AnthropicModel
    from .ocr import RapidOcrEngine
    from .supabase_store import SupabaseCounter, SupabaseRegistry, SupabaseStore, verify_user

    url, anon, service = os.environ["SUPABASE_URL"], os.environ["SUPABASE_ANON_KEY"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    http = httpx.Client(timeout=30)
    registry: Registry = SupabaseRegistry(url, service, client=http)
    down = {s.strip() for s in os.environ.get("VERIFICATION_DEMO_DOWN_SOURCE", "").split(",") if s.strip()}
    if down:  # demo switch: show source_unavailable live
        registry = DownRegistry(registry, down)
    return Deps(
        verify=lambda jwt: verify_user(url, anon, jwt, client=http),
        store_for=lambda jwt: SupabaseStore(url, anon, service, jwt, client=http),
        model=AnthropicModel.from_env(counter=SupabaseCounter(url, service, client=http)),
        ocr=RapidOcrEngine(),
        registry=registry,
        flagger=AnthropicFlagger.from_env(counter=SupabaseCounter(url, service, client=http, rpc="verification_take_call")),
    )
