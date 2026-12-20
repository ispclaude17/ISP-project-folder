"""Run both agents' API on this computer so the customer and operator sites work end to end.

    cd checker && .venv/bin/python -m scripts.serve_local        # http://localhost:8787

It serves the same handlers as the Vercel functions: /api/upload, /api/status, /api/submit (Intake, then Verification
and the agent's decision on hand-over), /api/rules, /api/decide and /api/letters (staff-only screens). Settings come from the environment or from `checker/.env`
(copy `.env.example`); keys are never printed. Local use only: it allows any website origin, so do not expose it.
"""

import json
import os
import sys
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from checker.intake.web import Deps, decide_deps_from_env, deps_from_env, letters_deps_from_env, rules_deps_from_env, run
from checker.verification.decide_web import DecideDeps, run_decide
from checker.verification.letters_web import LettersDeps, run_letters
from checker.verification.rules_web import RulesDeps, run_rules

INTAKE_ACTIONS = {"upload", "status", "submit"}


def load_env_file(path: Path) -> None:
    """KEY=value lines; real environment variables win. Values are never echoed."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def make_server(port: int, intake: Callable[[], Deps], rules: Callable[[], RulesDeps], decide: Callable[[], DecideDeps],
                letters: Callable[[], LettersDeps]) -> HTTPServer:
    cache: dict[str, Any] = {}

    class Handler(BaseHTTPRequestHandler):
        def _cors(self) -> None:
            self.send_header("access-control-allow-origin", "*")
            self.send_header("access-control-allow-headers", "authorization, content-type")
            self.send_header("access-control-allow-methods", "POST, OPTIONS")

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers.get("content-length") or 0))
            url = urlparse(self.path)
            auth = self.headers.get("authorization")
            try:
                if url.path == "/api/rules":
                    action = (parse_qs(url.query).get("action") or [""])[0]
                    status, payload = run_rules(action, auth, body, cache.setdefault("rules", rules()))
                elif url.path == "/api/letters":
                    action = (parse_qs(url.query).get("action") or [""])[0]
                    status, payload = run_letters(action, auth, body, cache.setdefault("letters", letters()))
                elif url.path == "/api/decide":
                    status, payload = run_decide(auth, body, cache.setdefault("decide", decide()))
                elif url.path.removeprefix("/api/") in INTAKE_ACTIONS and url.path.startswith("/api/"):
                    status, payload = run(url.path.removeprefix("/api/"), auth, body, cache.setdefault("intake", intake()))
                else:
                    status, payload = 404, {"error": "not found"}
            except KeyError as err:  # a setting is missing: say which one by name, never its value
                status, payload = 500, {"error": f"Missing setting {err}. Fill in checker/.env (see .env.example)."}
            except Exception as err:
                print(f"request failed: {type(err).__name__}", file=sys.stderr)  # type only: no values in logs
                status, payload = 500, {"error": "The service is not available right now."}
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self._cors()
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args: object) -> None:
            return  # paths can carry case ids; keep the console quiet

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main() -> None:
    load_env_file(Path(__file__).resolve().parent.parent / ".env")
    port = int(os.environ.get("PORT", "8787"))
    server = make_server(port, deps_from_env, rules_deps_from_env, decide_deps_from_env, letters_deps_from_env)
    print(f"Agents' API on http://localhost:{port}  (Ctrl+C to stop)")
    server.serve_forever()


if __name__ == "__main__":
    main()
