"""Vercel function: POST /api/letters?action=resend|flush. Staff analysts only: send an email to an applicant again, or send any that are waiting.

All the logic is in checker.verification.letters_web.
"""

import json
import os
from http.server import BaseHTTPRequestHandler

from urllib.parse import parse_qs, urlparse

from checker.intake.web import letters_deps_from_env
from checker.verification.letters_web import run_decide

_deps = None


def _cors(h: BaseHTTPRequestHandler) -> None:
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
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        try:
            _deps = _deps or letters_deps_from_env()
            action = (parse_qs(urlparse(self.path).query).get("action") or [""])[0]
            status, payload = run_letters(action, self.headers.get("authorization"), body, _deps)
        except Exception:  # a missing setting must not leak details to the browser
            status, payload = 500, {"error": "The service is not available right now."}
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        _cors(self)
        self.end_headers()
        self.wfile.write(data)
