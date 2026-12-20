"""Vercel function: POST /api/submit. All the logic is in checker.intake.web."""

import json
from http.server import BaseHTTPRequestHandler

from checker.intake.cors import send_cors
from checker.intake.web import deps_from_env, run

_deps = None


class handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self) -> None:
        self.send_response(204)
        send_cors(self)
        self.end_headers()

    def do_POST(self) -> None:
        global _deps
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        try:
            _deps = _deps or deps_from_env()
            status, payload = run("submit", self.headers.get("authorization"), body, _deps)
        except Exception as err:  # a missing setting must not leak details to the browser: only the kind of failure is logged
            print(f"FUNCTION_FAILED {type(err).__name__}")
            status, payload = 500, {"error": "The service is not available right now."}
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        send_cors(self)
        self.end_headers()
        self.wfile.write(data)
