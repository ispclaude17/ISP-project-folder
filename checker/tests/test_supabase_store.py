"""The Supabase store, tested against a mock HTTP transport: right URLs, and the right key for each kind of call."""

from typing import Any
import json
from datetime import UTC, date, datetime

from dataclasses import replace

import httpx
import pytest

from checker.intake.service import Case, ServiceError, StoredUpload
from checker.intake.supabase_store import SupabaseCounter, SupabaseDecisions, SupabaseRegistry, SupabaseStore, verify_user
from checker.intake.models import Flag
from checker.verification import Citation, CheckResult, VerificationResult
from checker.verification.decisions import Decision
from checker.verification.letters import Letter, StoredLetter
from checker.verification.lifecycle import BookState, Version
from checker.verification.tiers import Tier
from checker.verification.rules import AppliedRule, Rule
from checker.verification.supabase_rules import SupabaseRuleRepo

URL, ANON, SERVICE, USER_JWT = "https://proj.example.supabase.co", "anon-key", "service-key", "user-jwt"
CASE = {"id": "c1", "business_type": "partnership", "business_name": "Sharma Traders",
        "people": [{"name": "Asha Sharma", "role": "partner"}], "not_applicable": [], "run": 1, "contact_email": "asha@sharmatraders.example"}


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
    assert case.contact_email == "asha@sharmatraders.example"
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
                (Citation("document", "entity_pan", 1, None, "PAN: AAAFS1234K"),), "shape only", 2, "looks odd",
                (AppliedRule("R-1", "trdrs = traders", "Priya"),)),
), flags=(Flag("TYPE_MISMATCH", "partnership_deed", ("partnership_deed",)),), model_step="skipped: DAILY_CAP", rule_set_version=3)
TIER = Tier("medium", ("pan_format: needs_review",))
VERIFY_CASE = Case("c1", "partnership", "Sharma Traders", (), (), 1, "asha@sharmatraders.example")


def test_a_verification_is_saved_as_one_run_and_its_checks_with_the_service_key() -> None:
    store, seen = make({"attempt": [], "verification_runs": [{"id": "run-1"}], "verification_checks": []})

    attempt = store.save_verification(VERIFY_CASE, RESULT, TIER)

    attempts_get, run_post, checks_post = seen
    assert attempt == 1 and {bearer(r) for r in seen} == {SERVICE}
    assert "case_id=eq.c1" in str(attempts_get.url) and "run=eq.1" in str(attempts_get.url)
    assert json.loads(run_post.content) == {
        "case_id": "c1", "run": 1, "attempt": 1, "as_of": "2026-12-19", "business_name": "Sharma Traders",
        "business_type": "partnership", "model_step": "skipped: DAILY_CAP",
        "rule_set_version": 3, "declared_people": [], "contact_email": "asha@sharmatraders.example", "tier": "medium", "tier_reasons": ["pan_format: needs_review"], "flags": [{"code": "TYPE_MISMATCH", "subject": "partnership_deed", "documents": ["partnership_deed"]}],
    }
    assert run_post.headers["prefer"].endswith("return=representation")
    (row,) = json.loads(checks_post.content)
    assert row["run_id"] == "run-1" and row["check_id"] == "pan_format" and row["status"] == "verified" and row["position"] == 0
    assert row["values"] == {"entity_pan": "AAAFS1234K"} and row["citations"][0]["page"] == 1 and row["partly"] == "shape only"
    assert row["retries"] == 2 and row["model_flag"] == "looks odd" and row["applied_rules"] == [
        {"id": "R-1", "text": "trdrs = traders", "approver": "Priya"}]


def test_a_second_save_for_the_same_run_is_the_next_attempt_and_the_old_one_is_untouched() -> None:
    store, seen = make({"attempt": [{"attempt": 1}], "verification_runs": [{"id": "run-2"}], "verification_checks": []})

    attempt = store.save_verification(VERIFY_CASE, RESULT, TIER)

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


def rule_repo(responses: dict[str, Any]) -> tuple[SupabaseRuleRepo, list[httpx.Request]]:
    store, seen = make(responses)
    return SupabaseRuleRepo(URL, SERVICE, client=store._http), seen


def test_only_new_and_changed_rows_are_written_and_a_clash_is_never_ignored() -> None:
    old = Rule("R-1", "abbreviation", "a", "b", "name", None, "x", status="approved")
    untouched = Rule("R-2", "abbreviation", "c", "d", "name", None, "x", status="approved")
    def row(r: Rule) -> dict[str, Any]:
        return {"id": r.id, "type": r.type, "find_text": r.find, "replace_text": r.replace, "field_kind": r.field_kind,
                "business_type": None, "status": r.status, "approver": "x", "approver_ids": [], "source_analysts": [], "cases": 0, "reason": ""}

    repo, seen = rule_repo({"verification_rules": [row(old), row(untouched)], "verification_rule_versions": []})
    state = repo.load()
    seen.clear()
    state.rules["R-1"] = Rule("R-1", "abbreviation", "a", "b", "name", None, "x", status="off")  # changed
    state.rules["R-3"] = Rule("R-3", "abbreviation", "e", "f", "name", None, "", status="pending", cases=3, source_analysts=frozenset({"a9"}),
                              approver_ids=("a1",), approver_names=("Priya",))  # new
    when = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
    state.versions.append(Version(1, "switch_off", "R-1", "Priya", when, "ok", (state.rules["R-1"],)))

    repo.save(state)

    new_post, changed_post, version_post = seen
    assert {bearer(r) for r in seen} == {SERVICE}
    assert "on_conflict" not in str(new_post.url) and "prefer" not in new_post.headers  # a plain insert: a clash is a 409, not a replacement
    assert [r["id"] for r in json.loads(new_post.content)] == ["R-3"] and json.loads(new_post.content)[0]["approver_names"] == ["Priya"]
    assert "merge-duplicates" in changed_post.headers["prefer"] and [r["id"] for r in json.loads(changed_post.content)] == ["R-1"]
    assert "prefer" not in version_post.headers and json.loads(version_post.content)[0]["number"] == 1


def test_a_clash_with_a_concurrent_request_is_an_error() -> None:
    repo, _ = rule_repo({"verification_rules": httpx.Response(409, json={})})
    state = BookState({"R-1": Rule("R-1", "abbreviation", "a", "b", "name", None, "x", status="pending")}, [])

    with pytest.raises(httpx.HTTPStatusError):
        repo.save(state)


def test_the_state_is_loaded_back_from_the_two_tables() -> None:
    row = {"id": "R-1", "type": "abbreviation", "find_text": "trdrs", "replace_text": "traders", "field_kind": "name", "business_type": None,
           "status": "approved", "approver": "Priya", "approver_ids": ["a1"], "source_analysts": [], "cases": 3, "reason": ""}
    version = {"number": 1, "action": "approve", "rule_id": "R-1", "who": "Priya", "at": "2026-12-20T09:00:00+00:00", "why": "ok", "rules": [
        {**row, "find": "trdrs", "replace": "traders"}]}
    repo, seen = rule_repo({"verification_rules": [row], "verification_rule_versions": [version]})

    state = repo.load()

    assert state.rules["R-1"].find == "trdrs" and state.rules["R-1"].approver_ids == ("a1",)
    assert state.versions[0].rules[0].id == "R-1" and state.versions[0].at.year == 2026
    assert {bearer(r) for r in seen} == {SERVICE}


def test_the_analyst_is_known_from_the_token_and_the_role_on_the_staff_table() -> None:
    from checker.verification.supabase_rules import analyst_for

    store, seen = make({"/auth/v1/user": {"id": "u-1", "email": "priya@example.test"}, "intake_staff": [{"role": "analyst"}]})

    who = analyst_for(URL, ANON, SERVICE, "tok", store._http)

    assert (who.id, who.name, who.role) == ("u-1", "priya", "analyst")
    assert bearer(seen[0]) == "tok" and bearer(seen[1]) == SERVICE and "user_id=eq.u-1" in str(seen[1].url)


def test_someone_who_is_not_on_the_staff_table_is_refused() -> None:
    from checker.verification.supabase_rules import analyst_for

    store, _ = make({"/auth/v1/user": {"id": "u-2", "email": "x@example.test"}, "intake_staff": []})

    with pytest.raises(ServiceError) as caught:
        analyst_for(URL, ANON, SERVICE, "tok", store._http)
    assert caught.value.http_status == 403


def test_stored_runs_are_loaded_with_their_checks_for_replay() -> None:
    from checker.verification.supabase_rules import load_stored_runs

    store, seen = make({
        "verification_runs": [{"id": "r1", "case_id": "c1", "business_type": "partnership", "planted": False,
                               "declared_people": ["Asha Sharma"], "handled_by": ["a1"]}],
        "verification_checks": [{"run_id": "r1", "check_id": "business_name_agrees", "status": "needs_review", "values": {"a": "x", "b": "y"}}],
    })

    (run,) = load_stored_runs(URL, SERVICE, store._http)

    assert (run.run_id, run.case_id, run.people, run.handled_by) == ("r1", "c1", ("Asha Sharma",), frozenset({"a1"}))
    assert run.checks[0].status == "needs_review" and run.checks[0].values == {"a": "x", "b": "y"}
    assert {bearer(r) for r in seen} == {SERVICE}


def test_stored_runs_are_read_page_by_page_so_replay_never_sees_only_the_first_thousand() -> None:
    from checker.verification.supabase_rules import load_stored_runs

    pages: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        pages.append(url)
        offset = int(url.split("offset=")[1].split("&")[0])
        if "verification_runs" in url:
            return httpx.Response(200, json=[{"id": "r1", "case_id": "c1", "business_type": "llp", "planted": False, "declared_people": [], "handled_by": []}] if offset == 0 else [])
        n = 1000 if offset == 0 else 3  # a full page, then a short one
        return httpx.Response(200, json=[{"id": f"k{offset + i}", "run_id": "r1", "check_id": "x", "status": "verified", "values": {}} for i in range(n)])

    (run,) = load_stored_runs(URL, SERVICE, httpx.Client(transport=httpx.MockTransport(handler)))

    assert len(run.checks) == 1003 and sum("verification_checks" in u for u in pages) == 2


def test_a_re_check_that_clashes_on_the_attempt_number_is_retried_once_with_the_next_number() -> None:
    posts: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.method == "GET":
            return httpx.Response(200, json=[{"attempt": 1}] if not posts else [{"attempt": 1}, {"attempt": 2}])
        if "verification_runs" in url:
            posts.append(json.loads(request.content)["attempt"])
            return httpx.Response(409, json={}) if len(posts) == 1 else httpx.Response(201, json=[{"id": "run-9"}])
        return httpx.Response(201, json=[])

    store = SupabaseStore(URL, ANON, SERVICE, USER_JWT, client=httpx.Client(transport=httpx.MockTransport(handler)))

    assert store.save_verification(VERIFY_CASE, RESULT, TIER) == 3 and posts == [2, 3]


def test_decisions_are_read_oldest_first_with_the_service_key() -> None:
    row = {"id": "dec-1", "run": 1, "decision": "approve", "decided_by": "Agent", "auto": True, "tier": "verified", "reason": "ok", "created_at": "2026-12-20T10:00:00+00:00"}
    store, seen = make({"verification_decisions": [row]})

    (stored,) = store.decisions("c1")

    assert (stored.decision, stored.at) == (Decision("approve", "Agent", True, "verified", "ok", 1, "dec-1"), "2026-12-20T10:00:00+00:00")
    assert bearer(seen[0]) == SERVICE and "case_id=eq.c1" in str(seen[0].url) and "order=created_at.asc" in str(seen[0].url)


def test_a_decision_is_saved_as_a_new_row_and_a_new_run_is_a_conditional_update() -> None:
    store, seen = make({"verification_decisions": httpx.Response(201, json=[{"id": "dec-9"}]), "intake_cases": httpx.Response(204)})

    new_id = store.save_decision("c1", Decision("more", "Priya", False, "high", "Please send a current licence.", 2))
    store.start_new_run("c1", 2)

    post, patch = seen
    assert new_id == "dec-9" and post.headers["prefer"].endswith("return=representation")
    assert post.method == "POST" and {bearer(r) for r in seen} == {SERVICE}
    assert json.loads(post.content) == {"case_id": "c1", "run": 2, "decision": "more", "decided_by": "Priya", "auto": False, "tier": "high",
                                        "reason": "Please send a current licence."}
    assert patch.method == "PATCH" and "id=eq.c1" in str(patch.url) and "run=eq.2" in str(patch.url) and json.loads(patch.content) == {"run": 3}


def test_the_current_run_the_tier_of_a_run_and_whether_it_was_handed_over() -> None:
    store, _ = make({"intake_cases": [{"run": 4}], "verification_runs": [{"tier": "low"}], "intake_records": [{"id": "x"}]})

    assert store.current_run("c1") == 4 and store.tier_of_run("c1", 4) == "low" and store.handed_over("c1", 4) is True


LETTER = Letter("dec-1", 1, "approve", "asha@sharmatraders.example", "Your application for Sharma Traders was approved", "text", "<p>html</p>", None)
WORDED = replace(LETTER, wording="template", wording_note="MODEL_TIMEOUT")


def test_the_case_contact_and_the_previous_letter_are_read_with_the_service_key() -> None:
    store, seen = make({"intake_cases": [{"business_name": "Sharma Traders", "contact_email": "asha@sharmatraders.example"}],
                        "letters": [{"id": "l1", "decision_id": "dec-1", "run": 1, "created_at": "2026-12-20T10:00:00+00:00", "outcome": "approve", "status": "recorded"}]})

    contact = store.case_contact("c1")
    previous = store.previous_letter("c1")

    assert contact == ("Sharma Traders", "asha@sharmatraders.example")
    assert previous == StoredLetter("l1", "dec-1", 1, "2026-12-20T10:00:00+00:00", "approve", "recorded")
    assert {bearer(r) for r in seen} == {SERVICE} and "order=created_at.desc" in str(seen[1].url) and "limit=1" in str(seen[1].url)


def test_a_letter_is_saved_as_a_new_row_once_and_a_second_try_for_the_same_decision_is_none() -> None:
    store, seen = make({"/letters": httpx.Response(201, json=[{"id": "l1", "decision_id": "dec-1", "run": 1, "created_at": "2026-12-20T10:00:00+00:00", "outcome": "approve", "status": "waiting"}])})

    stored = store.save_letter("c1", LETTER)

    assert stored == StoredLetter("l1", "dec-1", 1, "2026-12-20T10:00:00+00:00", "approve", "waiting")
    body = json.loads(seen[0].content)
    assert body == {"case_id": "c1", "decision_id": "dec-1", "run": 1, "outcome": "approve", "to_email": "asha@sharmatraders.example",
                    "subject": LETTER.subject, "body_text": "text", "body_html": "<p>html</p>", "replaces": None, "status": "sending", "claims": 1,
                    "wording": "template", "wording_note": None}
    assert seen[0].headers["prefer"].endswith("return=representation") and bearer(seen[0]) == SERVICE
    clash, _ = make({"/letters": httpx.Response(409, json={"code": "23505"})})
    assert clash.save_letter("c1", LETTER) is None


def test_a_letters_sending_state_is_the_only_thing_that_is_updated() -> None:
    store, seen = make({"/letters": httpx.Response(204)})

    store.mark_letter("l1", "recorded")

    body = json.loads(seen[0].content)
    assert seen[0].method == "PATCH" and "id=eq.l1" in str(seen[0].url) and body["status"] == "recorded" and body["attempts"] == 0 and "status_at" in body
    assert "sent_at" not in body and body["last_error"] is None


def test_sent_and_failed_are_recorded_with_attempts_and_a_reason_code_only() -> None:
    store, seen = make({"/letters": httpx.Response(204)})

    store.mark_letter("l1", "sent", 2, None)
    store.mark_letter("l2", "failed", 4, "SMTPException")

    sent, failed = (json.loads(r.content) for r in seen)
    assert sent["status"] == "sent" and sent["attempts"] == 2 and "sent_at" in sent
    assert failed["status"] == "failed" and failed["attempts"] == 4 and failed["last_error"] == "SMTPException" and "sent_at" not in failed


def _outbox(rows: list[dict[str, Any]], patch_rows: list[dict[str, Any]]) -> tuple[SupabaseDecisions, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=rows if request.method == "GET" else patch_rows)

    return SupabaseDecisions(URL, SERVICE, client=httpx.Client(transport=httpx.MockTransport(handler))), seen


def test_why_the_template_was_used_instead_of_the_model_is_saved_with_the_letter() -> None:
    store, seen = make({"/letters": httpx.Response(201, json=[{"id": "l1", "decision_id": "dec-1", "run": 1, "created_at": "2026-12-20T10:00:00+00:00", "outcome": "approve", "status": "sending"}])})

    store.save_letter("c1", WORDED)

    body = json.loads(seen[0].content)
    assert body["wording"] == "template" and body["wording_note"] == "MODEL_TIMEOUT"


ROW = {"id": "l1", "decision_id": "dec-1", "run": 1, "created_at": "2026-12-20T10:00:00+00:00", "outcome": "more", "status": "waiting", "claims": 3,
       "status_at": "2026-12-20T10:00:00+00:00", "to_email": "asha@sharmatraders.example", "subject": "S", "body_text": "T", "body_html": "<p>H</p>", "replaces": None,
       "wording": "model", "wording_note": None}


def test_claiming_a_letter_is_a_compare_and_swap_on_its_claim_count_so_only_one_taker_wins() -> None:
    store, seen = _outbox([ROW], [{**ROW, "status": "sending", "claims": 4}])

    got = store.claim_letter("l1", ("waiting",), False)

    assert got is not None and got[0].status == "sending" and got[1].to_email == "asha@sharmatraders.example" and got[1].subject == "S"
    patch = seen[1]
    assert patch.method == "PATCH" and "claims=eq.3" in str(patch.url) and json.loads(patch.content)["claims"] == 4 and bearer(patch) == SERVICE
    lost, _ = _outbox([ROW], [])
    assert lost.claim_letter("l1", ("waiting",), False) is None  # someone else bumped the count first


def test_a_letter_in_a_state_that_is_not_allowed_is_not_claimed_and_a_stuck_one_only_when_stale() -> None:
    sent = {**ROW, "status": "sent"}
    stuck_new = {**ROW, "status": "sending", "status_at": datetime.now(UTC).isoformat()}
    stuck_old = {**ROW, "status": "sending", "status_at": "2026-01-01T00:00:00+00:00"}

    assert _outbox([sent], [sent])[0].claim_letter("l1", ("waiting",), True) is None
    assert _outbox([stuck_new], [stuck_new])[0].claim_letter("l1", ("waiting",), True) is None
    assert _outbox([stuck_old], [stuck_old])[0].claim_letter("l1", ("waiting",), True) is not None
    assert _outbox([sent], [sent])[0].claim_letter("l1", ("waiting", "sent"), False) is not None  # an analyst's resend


def test_the_letters_still_to_send_are_listed_oldest_first() -> None:
    store, seen = _outbox([{"id": "a"}, {"id": "b"}], [])

    assert store.due_letter_ids() == ["a", "b"] and "status=in.(waiting,sending)" in str(seen[0].url) and "order=created_at.asc" in str(seen[0].url)


def test_a_decision_the_database_refuses_as_a_duplicate_is_reported_as_a_conflict() -> None:
    from checker.verification.decisions import DecisionConflict

    store, _ = make({"verification_decisions": httpx.Response(409, json={"code": "23505"})})

    with pytest.raises(DecisionConflict):
        store.save_decision("c1", Decision("approve", "Priya", False, "high", "ok", 1))
