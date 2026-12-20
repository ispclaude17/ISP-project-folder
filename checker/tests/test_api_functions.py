"""The Vercel function files themselves: each loads, and each answers a browser's preflight only for the listed websites."""

import importlib.util
import threading
import urllib.request
from collections.abc import Iterator
from http.server import HTTPServer
from pathlib import Path
from typing import Any

import pytest

API = Path(__file__).resolve().parent.parent / "api"
NAMES = ["status", "submit", "upload", "rules", "decide", "letters"]
SITE = "https://customer.example.app"


def load(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(f"api_{name}", API / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(params=NAMES)
def server(request: pytest.FixtureRequest) -> Iterator[str]:
    httpd = HTTPServer(("127.0.0.1", 0), load(request.param).handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/api/{request.param}"
    httpd.shutdown()


def preflight(url: str, origin: str) -> Any:
    req = urllib.request.Request(url, method="OPTIONS", headers={"origin": origin})
    with urllib.request.urlopen(req) as r:
        return r


def test_a_listed_website_is_allowed_to_call_and_another_is_not(server: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INTAKE_ALLOWED_ORIGIN", f"{SITE},https://operator.example.app")

    allowed, other = preflight(server, SITE), preflight(server, "https://evil.example")

    assert allowed.status == 204 and allowed.headers["access-control-allow-origin"] == SITE and "authorization" in allowed.headers["access-control-allow-headers"]
    assert other.headers.get("access-control-allow-origin") is None


def test_without_the_setting_no_website_is_allowed(server: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INTAKE_ALLOWED_ORIGIN", raising=False)

    assert preflight(server, SITE).headers.get("access-control-allow-origin") is None
