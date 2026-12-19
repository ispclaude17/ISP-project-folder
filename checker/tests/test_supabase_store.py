"""The Supabase store, tested against a mock HTTP transport: right URLs, and the right key for each kind of call."""

from typing import Any
import json
from datetime import date

import httpx
import pytest

from checker.intake.service import Case, ServiceError, StoredUpload
from checker.intake.supabase_store import SupabaseCounter, SupabaseRegistry, SupabaseStore, verify_user
from checker.intake.models import Flag
from checker.verification import Citation, CheckResult, VerificationResult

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

    allowed = SupabaseCounter(URL, SERVICE, client=client, rpc="verification_take_call").take("2026-12-20", 500)

    assert allowed is False
    assert str(seen[0].url).endswith("/rest/v1/rpc/verification_take_call")
    assert json.loads(seen[0].content) == {"d": "2026-12-20", "lim": 500}
    assert bearer(seen[0]) == SERVICE


def test_a_token_is_checked_with_supabase_before_anything_else() -> None:
    ok = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"id": "user-1"})))
    bad = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={})))

    assert verify_user(URL, ANON, USER_JWT, client=ok) == "user-1"
    with pytest.raises(ServiceError) as caught:
        verify_user(URL, ANON, "forged", client=bad)
    assert caught.value.http_status == 401


RESULT = VerificationResult(date(2026, 12, 19), (
    CheckResult("pan_format", "Identifiers", "PAN format", "RBI", "verified", "ok", {"entity_pan": "AAAFS1234K"}, None,
                (Citation("document", "entity_pan", 1, None, "PAN: AAAFS1234K"),), "shape only", 2, "looks odd"),
), flags=(Flag("TYPE_MISMATCH", "partnership_deed", ("partnership_deed",)),), model_step="skipped: DAILY_CAP")
VERIFY_CASE = Case("c1", "partnership", "Sharma Traders", (), (), 1)


def test_a_verification_is_saved_as_one_run_and_its_checks_with_the_service_key() -> None:
    store, seen = make({"attempt": [], "verification_runs": [{"id": "run-1"}], "verification_checks": []})

    attempt = store.save_verification(VERIFY_CASE, RESULT)

    attempts_get, run_post, checks_post = seen
    assert attempt == 1 and {bearer(r) for r in seen} == {SERVICE}
    assert "case_id=eq.c1" in str(attempts_get.url) and "run=eq.1" in str(attempts_get.url)
    assert json.loads(run_post.content) == {
        "case_id": "c1", "run": 1, "attempt": 1, "as_of": "2026-12-19", "business_name": "Sharma Traders",
        "business_type": "partnership", "model_step": "skipped: DAILY_CAP",
        "flags": [{"code": "TYPE_MISMATCH", "subject": "partnership_deed", "documents": ["partnership_deed"]}],
    }
    assert run_post.headers["prefer"].endswith("return=representation")
    (row,) = json.loads(checks_post.content)
    assert row["run_id"] == "run-1" and row["check_id"] == "pan_format" and row["status"] == "verified" and row["position"] == 0
    assert row["values"] == {"entity_pan": "AAAFS1234K"} and row["citations"][0]["page"] == 1 and row["partly"] == "shape only"
    assert row["retries"] == 2 and row["model_flag"] == "looks odd"


def test_a_second_save_for_the_same_run_is_the_next_attempt_and_the_old_one_is_untouched() -> None:
    store, seen = make({"attempt": [{"attempt": 1}], "verification_runs": [{"id": "run-2"}], "verification_checks": []})

    attempt = store.save_verification(VERIFY_CASE, RESULT)

    assert attempt == 2
    assert json.loads(seen[1].content)["attempt"] == 2
    assert [r.method for r in seen] == ["GET", "POST", "POST"]  # nothing is updated or deleted


def test_the_registry_is_read_with_the_service_key_by_exact_key() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        found = "registry_gstin" in str(request.url) and "24AAAFS1234K1ZH" in str(request.url)
        return httpx.Response(200, json=[{"key": "24AAAFS1234K1ZH", "record_id": "g1", "name": "SHARMA TRADERS", "address": "A"}] if found else [])

    registry = SupabaseRegistry(URL, SERVICE, client=httpx.Client(transport=httpx.MockTransport(handler)))

    record = registry.lookup("gstin", "24AAAFS1234K1ZH")
    assert record is not None and record.name == "SHARMA TRADERS" and record.record_id == "g1"
    assert registry.lookup("pan", "NOPE") is None
    assert {bearer(r) for r in seen} == {SERVICE}
    assert "registry_pan" in str(seen[1].url)


def test_a_registry_that_cannot_be_reached_is_reported_as_unavailable() -> None:
    from checker.verification import SourceUnavailable

    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503, json={})))

    with pytest.raises(SourceUnavailable):
        SupabaseRegistry(URL, SERVICE, client=client).lookup("pan", "AAAFS1234K")
