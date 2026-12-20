"""The local Supabase stand-in, exercised by the project's own Supabase clients: if they work here, the agents work here."""

import json
import threading
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pgserver
import psycopg
import pytest

from checker.intake.service import ServiceError
from checker.intake.supabase_store import SupabaseCounter, SupabaseRegistry, SupabaseStore, verify_user
from checker.verification.lifecycle import RuleBook
from checker.verification.supabase_rules import SupabaseRuleRepo, analyst_for
from scripts import local_supabase as ls
from scripts.demo_stack import SQL

PORT = 54399


class Stack:
    def __init__(self, base: str, accounts: ls.Accounts, http: httpx.Client) -> None:
        self.base, self.accounts, self.http = base, accounts, http


@pytest.fixture(scope="module")
def stack(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Stack]:
    root = tmp_path_factory.mktemp("demo")
    server = pgserver.get_server(root / "db", cleanup_mode="stop")  # type: ignore[attr-defined]
    with psycopg.connect(server.get_uri(), autocommit=True) as conn:
        for path in SQL:
            conn.execute(path.read_text())
        accounts = ls.Accounts()
        staff = accounts.add("staff@demo.test", "pw-staff")
        accounts.add("alice@demo.test", "pw-alice")
        conn.execute("insert into intake_staff (user_id, role) values (%s, 'analyst')", (staff["id"],))
    (root / "files").mkdir()
    api = ls.make_server(PORT, ls.Database(server.get_uri()), accounts, root / "files")
    threading.Thread(target=api.serve_forever, daemon=True).start()
    yield Stack(f"http://127.0.0.1:{PORT}", accounts, httpx.Client(timeout=10))
    api.shutdown()
    server.cleanup()


def login(s: Stack, email: str, password: str) -> str:
    r = s.http.post(f"{s.base}/auth/v1/token?grant_type=password", json={"email": email, "password": password}, headers={"apikey": ls.ANON_KEY})
    assert r.status_code == 200, r.text
    return str(r.json()["access_token"])


def test_sign_up_sign_in_and_a_wrong_password(stack: Stack) -> None:
    new = stack.http.post(f"{stack.base}/auth/v1/signup", json={"email": "New@Demo.test", "password": "pw"})
    assert new.status_code == 200 and new.json()["user"]["email"] == "new@demo.test" and new.json()["access_token"]
    assert stack.http.post(f"{stack.base}/auth/v1/signup", json={"email": "new@demo.test", "password": "x"}).status_code == 422
    bad = stack.http.post(f"{stack.base}/auth/v1/token?grant_type=password", json={"email": "alice@demo.test", "password": "nope"})
    assert bad.status_code == 400 and bad.json()["error_description"] == "Invalid login credentials"
    token = login(stack, "alice@demo.test", "pw-alice")
    assert verify_user(stack.base, ls.ANON_KEY, token, client=stack.http)
    with pytest.raises(ServiceError):
        verify_user(stack.base, ls.ANON_KEY, "garbage", client=stack.http)


def test_row_level_security_is_the_real_one_so_an_applicant_sees_only_their_own_cases(stack: Stack) -> None:
    alice, bob = login(stack, "alice@demo.test", "pw-alice"), stack.accounts.session(stack.accounts.add("bob@demo.test", "pw-bob"))["access_token"]

    def h(t: str) -> dict[str, str]:
        return {"apikey": ls.ANON_KEY, "authorization": f"Bearer {t}", "prefer": "return=representation", "accept": "application/vnd.pgrst.object+json"}

    made = stack.http.post(f"{stack.base}/rest/v1/intake_cases", headers=h(alice), json={"business_type": "partnership", "business_name": "Sharma Traders", "people": [], "contact_email": "a@x.test"})
    assert made.status_code == 201 and made.json()["business_name"] == "Sharma Traders"
    mine = stack.http.get(f"{stack.base}/rest/v1/intake_cases?select=*&order=created_at.desc", headers={"apikey": ls.ANON_KEY, "authorization": f"Bearer {alice}"})
    theirs = stack.http.get(f"{stack.base}/rest/v1/intake_cases?select=*", headers={"apikey": ls.ANON_KEY, "authorization": f"Bearer {bob}"})
    anon = stack.http.get(f"{stack.base}/rest/v1/intake_cases?select=*", headers={"apikey": ls.ANON_KEY})
    assert len(mine.json()) == 1 and theirs.json() == [] and anon.status_code in (401, 403)
    patched = stack.http.patch(f"{stack.base}/rest/v1/intake_cases?id=eq.{made.json()['id']}", headers={"apikey": ls.ANON_KEY, "authorization": f"Bearer {alice}"},
                               json={"not_applicable": [{"requirement_id": "bank:gst", "reason": "BELOW_GST_THRESHOLD"}]})
    assert patched.status_code == 204, patched.text


def test_the_python_store_and_registry_work_against_it(stack: Stack) -> None:
    alice = login(stack, "alice@demo.test", "pw-alice")
    case = stack.http.post(f"{stack.base}/rest/v1/intake_cases", headers={"apikey": ls.ANON_KEY, "authorization": f"Bearer {alice}", "prefer": "return=representation"},
                           json={"business_type": "llp", "business_name": "Patel LLP", "people": [], "contact_email": "a@x.test"}).json()[0]
    store = SupabaseStore(stack.base, ls.ANON_KEY, ls.SERVICE_KEY, alice, client=stack.http)

    got = store.get_case(case["id"])
    registry = SupabaseRegistry(stack.base, ls.SERVICE_KEY, client=stack.http)

    assert got is not None and got.business_name == "Patel LLP" and store.list_uploads(case["id"]) == []
    record = registry.lookup("pan", "AAAFS1234K")
    assert record is not None and record.name == "Sharma Traders" and registry.lookup("pan", "ZZZZZ9999Z") is None


def test_the_daily_cap_counters_and_the_rule_book_work_through_rpc_and_upserts(stack: Stack) -> None:
    counter = SupabaseCounter(stack.base, ls.SERVICE_KEY, client=stack.http, rpc="verification_take_call")
    assert [counter.take("2031-05-05", 2) for _ in range(3)] == [True, True, False]
    book = RuleBook(SupabaseRuleRepo(stack.base, ls.SERVICE_KEY, client=stack.http))
    who = analyst_for(stack.base, ls.ANON_KEY, ls.SERVICE_KEY, login(stack, "staff@demo.test", "pw-staff"), stack.http)
    assert who.role == "analyst"

    rule = book.draft(who, "abbreviation", "trdrs", "traders", "name", "partnership", "demo")
    other = type(who)("zz", "Other", "analyst")
    book.approve(rule.id, other, "ok", [])
    reloaded = RuleBook(SupabaseRuleRepo(stack.base, ls.SERVICE_KEY, client=stack.http))

    assert reloaded.current().version == 1 and [r.status for r in reloaded.current().rules] == ["approved"]


def test_a_file_is_uploaded_with_multipart_and_only_its_owner_can_read_it(stack: Stack) -> None:
    alice = login(stack, "alice@demo.test", "pw-alice")
    case = stack.http.post(f"{stack.base}/rest/v1/intake_cases", headers={"apikey": ls.ANON_KEY, "authorization": f"Bearer {alice}", "prefer": "return=representation"},
                           json={"business_type": "llp", "business_name": "Rao LLP", "people": [], "contact_email": "a@x.test"}).json()[0]
    path = f"{case['id']}/gst/a.pdf"
    auth = {"apikey": ls.ANON_KEY, "authorization": f"Bearer {alice}"}

    up = stack.http.post(f"{stack.base}/storage/v1/object/intake-files/{path}", headers=auth, files={"": ("a.pdf", b"%PDF-demo", "application/pdf")}, data={"cacheControl": "3600"})
    again = stack.http.post(f"{stack.base}/storage/v1/object/intake-files/{path}", headers={**auth, "x-upsert": "false"}, files={"": ("a.pdf", b"%PDF-demo", "application/pdf")})
    mine = stack.http.get(f"{stack.base}/storage/v1/object/authenticated/intake-files/{path}", headers=auth)
    bob = stack.accounts.session(stack.accounts.users["alice@demo.test"] | {"id": str(uuid.uuid4())})["access_token"]
    theirs = stack.http.get(f"{stack.base}/storage/v1/object/authenticated/intake-files/{path}", headers={"apikey": ls.ANON_KEY, "authorization": f"Bearer {bob}"})
    elsewhere = stack.http.post(f"{stack.base}/storage/v1/object/intake-files/{uuid.uuid4()}/gst/a.pdf", headers=auth, files={"": ("a.pdf", b"x", "application/pdf")})

    assert up.status_code == 200 and again.status_code == 400 and mine.content == b"%PDF-demo"
    assert theirs.status_code == 404 and elsewhere.status_code in (400, 401, 403)


def test_an_update_that_asks_for_the_changed_rows_gets_the_tables_own_columns_back(stack: Stack) -> None:
    alice = login(stack, "alice@demo.test", "pw-alice")
    auth = {"apikey": ls.ANON_KEY, "authorization": f"Bearer {alice}"}
    case = stack.http.post(f"{stack.base}/rest/v1/intake_cases", headers={**auth, "prefer": "return=representation"},
                           json={"business_type": "llp", "business_name": "Update LLP", "people": [], "contact_email": "a@x.test"}).json()[0]

    got = stack.http.patch(f"{stack.base}/rest/v1/intake_cases?id=eq.{case['id']}", headers={**auth, "prefer": "return=representation"}, json={"not_applicable": []})

    assert got.status_code == 200 and got.json()[0]["business_name"] == "Update LLP" and got.json()[0]["id"] == case["id"]
