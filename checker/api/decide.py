"""Vercel function: POST /api/decide. Staff analysts only: approve, request more documents, or reject an application.

All the logic is in checker.verification.decide_web.
"""

import sys
from pathlib import Path
import json
from http.server import BaseHTTPRequestHandler

# Vercel does not install this project's own package once the bundle is large, so load it from the files shipped with the function.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from checker.intake.cors import send_cors
from checker.intake.web import decide_deps_from_env
from checker.verification.decide_web import run_decide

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
            _deps = _deps or decide_deps_from_env()
            status, payload = run_decide(self.headers.get("authorization"), body, _deps)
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
