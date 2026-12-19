"""The Supabase store, tested against a mock HTTP transport: right URLs, and the right key for each kind of call."""

from typing import Any
import json

import httpx
import pytest

from checker.intake.service import ServiceError, StoredUpload
from checker.intake.supabase_store import SupabaseCounter, SupabaseStore, verify_user

URL, ANON, SERVICE, USER_JWT = "https://proj.example.supabase.co", "anon-key", "service-key", "user-jwt"
CASE = {"id": "c1", "business_type": "partnership", "business_name": "Sharma Traders",
        "people": [{"name": "Asha Sharma", "role": "partner"}], "not_applicable": [], "run": 1}


def make(responses: dict[str, Any]) -> tuple[SupabaseStore, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        for fragment, body in responses.items():
            if fragment in str(request.url):
                if isinstance(body, httpx.Response):
                    return body
                return httpx.Response(200, json=body)
        return httpx.Response(404, json={})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return SupabaseStore(URL, ANON, SERVICE, USER_JWT, client=client), seen


def bearer(request: httpx.Request) -> str:
    return request.headers["authorization"].removeprefix("Bearer ")


def test_the_case_is_read_with_the_applicants_own_token_so_the_database_decides_ownership() -> None:
    store, seen = make({"intake_cases": [CASE]})

    case = store.get_case("c1")

    assert case is not None and case.business_type == "partnership" and case.people[0]["name"] == "Asha Sharma"
    assert bearer(seen[0]) == USER_JWT and seen[0].headers["apikey"] == ANON


def test_a_case_the_database_does_not_show_is_none() -> None:
    store, _ = make({"intake_cases": []})

    assert store.get_case("someone-elses") is None


def test_the_file_is_downloaded_with_the_applicants_token() -> None:
    store, seen = make({"/storage/v1/object/authenticated/intake-files/c1/gst/a.pdf": httpx.Response(200, content=b"%PDF-x")})

    assert store.download("c1/gst/a.pdf") == b"%PDF-x"
    assert bearer(seen[0]) == USER_JWT


def test_a_file_the_applicant_may_not_see_is_reported_as_not_found() -> None:
    store, _ = make({})

    with pytest.raises(ServiceError) as caught:
        store.download("c2/gst/a.pdf")
    assert caught.value.http_status == 404


def test_writes_and_cross_case_reads_use_the_service_key_never_the_applicants_token() -> None:
    store, seen = make({"intake_uploads": [], "intake_records": [{"id": "r"}]})

    store.save_upload("c1", StoredUpload("gst", "c1/gst/a.pdf", "h", "added", None, {"x": 1}))
    store.list_uploads("c1")
    store.uploads_in_last_hour("c1")
    assert store.handed_over("c1", 1) is True
    store.save_record("c1", 1, {"complete": True})

    assert {bearer(r) for r in seen} == {SERVICE}
    posted = json.loads(seen[0].content)
    assert posted["case_id"] == "c1" and posted["status"] == "added" and posted["reading"] == {"x": 1}
    record_post = json.loads(seen[-1].content)
    assert record_post["run"] == 1 and record_post["handed_over_at"]


def test_uploads_are_listed_oldest_first_and_counted_within_the_hour() -> None:
    row = {"slot": "gst", "file_path": "p", "file_hash": "h", "status": "added", "error_code": None, "reading": None}
    store, seen = make({"intake_uploads": [row, row]})

    uploads = store.list_uploads("c1")
    count = store.uploads_in_last_hour("c1")

    assert [u.slot for u in uploads] == ["gst", "gst"] and count == 2
    assert "order=created_at.asc" in str(seen[0].url)
    assert "created_at=gte." in str(seen[1].url)


def test_the_daily_cap_counter_calls_the_atomic_database_function() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=False)

    client = httpx.Client(transport=httpx.MockTransport(handler))

    allowed = SupabaseCounter(URL, SERVICE, client=client).take("2026-12-20", 500)

    assert allowed is False
    assert str(seen[0].url).endswith("/rest/v1/rpc/intake_take_call")
    assert json.loads(seen[0].content) == {"d": "2026-12-20", "lim": 500}
    assert bearer(seen[0]) == SERVICE


def test_a_token_is_checked_with_supabase_before_anything_else() -> None:
    ok = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"id": "user-1"})))
    bad = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={})))

    assert verify_user(URL, ANON, USER_JWT, client=ok) == "user-1"
    with pytest.raises(ServiceError) as caught:
        verify_user(URL, ANON, "forged", client=bad)
    assert caught.value.http_status == 401
