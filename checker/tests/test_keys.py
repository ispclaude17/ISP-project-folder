"""Both kinds of Supabase service key work: the old JWT and the new sb_secret_ key."""

import httpx

from checker.intake.keys import key_headers
from checker.intake.supabase_store import SupabaseCounter, SupabaseDecisions, SupabaseRegistry, SupabaseStore
from checker.verification.supabase_rules import SupabaseRuleRepo, load_stored_runs

LEGACY, NEW = "eyJhbGciOi.payload.signature", "sb_secret_abc123"


def test_an_old_key_goes_in_both_headers_and_a_new_style_key_only_in_apikey() -> None:
    assert key_headers(LEGACY) == {"apikey": LEGACY, "Authorization": f"Bearer {LEGACY}"}
    assert key_headers(NEW) == {"apikey": NEW}


def recorder() -> tuple[httpx.Client, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[])

    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def test_every_service_call_follows_the_rule_with_either_key() -> None:
    for key, bearer in ((LEGACY, True), (NEW, False)):
        client, seen = recorder()
        SupabaseStore("https://x.supabase.co", "anon", key, "user-jwt", client=client).list_uploads("c1")
        SupabaseDecisions("https://x.supabase.co", key, client=client).decisions("c1")
        SupabaseRegistry("https://x.supabase.co", key, client=client).lookup("pan", "AAAFS1234K")
        SupabaseRuleRepo("https://x.supabase.co", key, client=client).load()
        load_stored_runs("https://x.supabase.co", key, client)
        SupabaseCounter("https://x.supabase.co", key, client=client).take("2026-12-20", 5)

        assert seen and all(r.headers["apikey"] == key for r in seen)
        assert all(("authorization" in r.headers) is bearer for r in seen), (key, [str(r.url) for r in seen if ("authorization" in r.headers) is not bearer])
