"""Vercel function: POST /api/status. All the logic is in checker.intake.web."""

import json
from http.server import BaseHTTPRequestHandler

from checker.intake.web import deps_from_env, run

_deps = None


class handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        global _deps
        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length)
        try:
            _deps = _deps or deps_from_env()
            status, payload = run("status", self.headers.get("authorization"), body, _deps)
        except Exception:  # a missing setting must not leak details to the browser
            status, payload = 500, {"error": "The service is not available right now."}
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
