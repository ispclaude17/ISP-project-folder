"""The local API server: routing, CORS for sites opened from a file, and that a missing setting is named without a value."""

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest

from checker.intake.web import Deps
from checker.verification import Settings
from checker.verification.lifecycle import Analyst, RuleBook
from checker.verification.rules_web import RulesDeps
from scripts.serve_local import load_env_file, make_server

from checker.verification.decide_web import DecideDeps
from checker.verification.letters_web import LettersDeps

from tests.test_decide_web import deps
from tests.test_decisions import MemoryDecisions
from tests.test_mail import MemoryOutbox
from tests.test_rules_web import Proposer, runs


def rules_deps() -> RulesDeps:
    book = RuleBook(settings=Settings(), clock=lambda: datetime(2026, 12, 20, tzinfo=UTC))
    return RulesDeps(lambda t: Analyst("a1", "Priya", "analyst"), lambda: book, runs, Proposer())


def decide_deps() -> DecideDeps:
    return deps(MemoryDecisions(tiers={1: "high"}))[0]


def letters_deps() -> LettersDeps:
    box = MemoryOutbox()
    box.add("a", "failed")
    from tests.test_letters_web import deps as letters_deps_for

    return letters_deps_for(box)


def missing() -> Deps:
    raise KeyError("SUPABASE_URL")


@pytest.fixture()
def base() -> Iterator[str]:
    server = make_server(0, missing, rules_deps, decide_deps, letters_deps)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def post(url: str, body: dict[str, Any] | None = None, token: str | None = "t") -> tuple[int, dict[str, Any], Any]:
    req = urllib.request.Request(url, data=json.dumps(body or {}).encode(), method="POST", headers={"authorization": f"Bearer {token}"} if token else {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read()), r.headers
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read()), err.headers


def test_the_rules_route_reaches_the_rule_book_and_allows_a_site_opened_from_a_file(base: str) -> None:
    status, out, headers = post(f"{base}/api/rules?action=suggest")

    assert status == 200 and [r["id"] for r in out["pending"]] == ["R-1"] and headers["access-control-allow-origin"] == "*"


def test_a_browser_preflight_is_answered_and_unknown_paths_are_404(base: str) -> None:
    req = urllib.request.Request(f"{base}/api/rules?action=suggest", method="OPTIONS")
    with urllib.request.urlopen(req) as r:
        assert r.status == 204 and "authorization" in r.headers["access-control-allow-headers"]
    assert post(f"{base}/api/nothing")[0] == 404


def test_a_missing_setting_is_named_and_never_shown_with_a_value(base: str) -> None:
    status, out, _ = post(f"{base}/api/status", {"case_id": "c"})

    assert status == 500 and "SUPABASE_URL" in out["error"] and "checker/.env" in out["error"]


def test_the_env_file_fills_settings_but_never_overrides_the_real_environment(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".env").write_text("# note\nA_SETTING='from-file'\nB_SETTING=also-file\n")
    monkeypatch.setenv("B_SETTING", "from-environment")
    monkeypatch.delenv("A_SETTING", raising=False)

    load_env_file(tmp_path / ".env")

    import os
    assert os.environ["A_SETTING"] == "from-file" and os.environ["B_SETTING"] == "from-environment"
    monkeypatch.delenv("A_SETTING")


def test_the_decide_route_reaches_the_decision_rules(base: str) -> None:
    status, out, _ = post(f"{base}/api/decide", {"case_id": "c1", "run": 1, "decision": "approve", "reason": "Checked the evidence."}, token="tok-priya")

    assert status == 200 and out["decision"]["by"] == "Priya"


def test_the_letters_route_reaches_the_resend_rules(base: str) -> None:
    status, out, _ = post(f"{base}/api/letters?action=resend", {"letter_id": "a"}, token="tok-priya")

    assert status == 200 and out["letter"]["state"] == "sent"
