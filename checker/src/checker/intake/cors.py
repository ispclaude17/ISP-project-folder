"""Which website may call the functions from a browser: a comma-separated list in INTAKE_ALLOWED_ORIGIN, matched exactly."""

from http.server import BaseHTTPRequestHandler
import os


def allowed_origin(request_origin: str | None, allowed: str | None) -> str | None:
    """The origin to echo back, or None. Never `*`: only a site on the list, exactly as written (a trailing slash is ignored)."""
    if not request_origin or not allowed:
        return None
    listed = {o.strip().rstrip("/") for o in allowed.split(",") if o.strip()}
    return request_origin if request_origin.rstrip("/") in listed else None


def send_cors(h: BaseHTTPRequestHandler) -> None:
    origin = allowed_origin(h.headers.get("origin"), os.environ.get("INTAKE_ALLOWED_ORIGIN"))
    h.send_header("vary", "origin")
    if origin:
        h.send_header("access-control-allow-origin", origin)
        h.send_header("access-control-allow-headers", "authorization, content-type")
        h.send_header("access-control-allow-methods", "POST, OPTIONS")
