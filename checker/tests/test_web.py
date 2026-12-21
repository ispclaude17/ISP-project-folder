"""The request router behind the Vercel functions: sign-in required, inputs checked, errors mapped to codes."""

import json
from typing import Any

import pytest

from checker.intake.service import ServiceError
from checker.intake.web import Deps, run
from tests import packs
from checker.intake.demo_reader import LabelledLineModel
from tests.test_service import FakeStore, sharma_registry


def deps(store: FakeStore | None = None, user: str = "user-1") -> Deps:
    the_store = store or FakeStore()

    def verify(jwt: str) -> str:
        if jwt != "good-token":
            raise ServiceError("please sign in again", 401)
        return user

    return Deps(verify=verify, store_for=lambda jwt: the_store, model=LabelledLineModel(), ocr=None, registry=sharma_registry())


def call(action: str, body: dict[str, Any] | bytes, token: str | None = "good-token", d: Deps | None = None) -> tuple[int, dict[str, Any]]:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return run(action, f"Bearer {token}" if token else None, raw, d or deps())


def test_every_call_needs_a_valid_sign_in() -> None:
    assert call("status", {"case_id": "case-1"}, token=None)[0] == 401
    assert call("status", {"case_id": "case-1"}, token="forged")[0] == 401


@pytest.mark.parametrize("body", [b"not json", b"[]", b"{}", b'{"case_id": 5}'])
def test_malformed_bodies_are_a_400(body: bytes) -> None:
    assert call("status", body)[0] == 400


def test_an_unknown_action_is_a_404() -> None:
    assert call("delete_everything", {"case_id": "case-1"})[0] == 404


def test_status_upload_and_submit_work_through_the_router() -> None:
    store = FakeStore()
    store.files["case-1/gst/gst.pdf"] = packs.pdf_for("gst").content

    code, out = call("upload", {"case_id": "case-1", "slot": "gst", "file_path": "case-1/gst/gst.pdf", "file_name": "gst.pdf"}, d=deps(store))
    assert (code, out["status"]) == (200, "added")

    code, out = call("status", {"case_id": "case-1"}, d=deps(store))
    assert code == 200 and out["status"] == "open" and out["complete"] is False

    code, out = call("submit", {"case_id": "case-1"}, d=deps(store))
    assert code == 200 and out["status"] == "incomplete"


def test_a_file_path_outside_the_cases_own_folder_is_refused() -> None:
    code, out = call("upload", {"case_id": "case-1", "slot": "gst", "file_path": "other-case/gst/x.pdf", "file_name": "x.pdf"})

    assert code == 400 and "folder" in out["error"]


def test_service_errors_become_their_status_codes_with_a_plain_message() -> None:
    store = FakeStore(recent=30)
    store.files["case-1/gst/gst.pdf"] = packs.pdf_for("gst").content

    code, out = call("upload", {"case_id": "case-1", "slot": "gst", "file_path": "case-1/gst/gst.pdf", "file_name": "gst.pdf"}, d=deps(store))

    assert code == 429 and "try again later" in out["error"]
    assert call("status", {"case_id": "nobody"})[0] == 404


def test_the_daily_cap_gets_a_plain_message_not_a_500() -> None:
    from checker.intake.model import DailyCapReached

    class Failing(LabelledLineModel):
        def __init__(self, err: Exception) -> None:
            self.err = err

        def read(self, request: Any) -> Any:
            raise self.err

    store = FakeStore()
    store.files["case-1/gst/gst.pdf"] = packs.pdf_for("gst").content
    body = {"case_id": "case-1", "slot": "gst", "file_path": "case-1/gst/gst.pdf", "file_name": "gst.pdf"}
    for err, code in ((DailyCapReached("cap"), 429),):
        d = deps(store)
        d = Deps(d.verify, d.store_for, Failing(err), None, d.registry)
        assert call("upload", body, d=d)[0] == code


def test_an_upload_with_no_slot_goes_to_the_sorter() -> None:
    store = FakeStore()
    store.files["case-1/dropped/a.pdf"] = packs.pdf_for("gst").content

    code, out = call("upload", {"case_id": "case-1", "file_path": "case-1/dropped/a.pdf", "file_name": "a.pdf"}, d=deps(store))

    assert (code, out["outcome"], out["slot"]) == (200, "placed", "gst")
