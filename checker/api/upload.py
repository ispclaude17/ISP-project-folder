"""Vercel function: POST /api/upload. All the logic is in checker.intake.web."""

import json
import os
from http.server import BaseHTTPRequestHandler

from checker.intake.web import deps_from_env, run

_deps = None


def _cors(h: BaseHTTPRequestHandler) -> None:
    # Only needed when the site and the functions are on different origins (VITE_INTAKE_API_URL).
    origin = os.environ.get("INTAKE_ALLOWED_ORIGIN")
    if origin:
        h.send_header("access-control-allow-origin", origin)
        h.send_header("access-control-allow-headers", "authorization, content-type")
        h.send_header("access-control-allow-methods", "POST, OPTIONS")


class handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self) -> None:
        self.send_response(204)
        _cors(self)
        self.end_headers()

    def do_POST(self) -> None:
        global _deps
        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length)
        try:
            _deps = _deps or deps_from_env()
            status, payload = run("upload", self.headers.get("authorization"), body, _deps)
        except Exception:  # a missing setting must not leak details to the browser
            status, payload = 500, {"error": "The service is not available right now."}
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        _cors(self)
        self.end_headers()
        self.wfile.write(data)
