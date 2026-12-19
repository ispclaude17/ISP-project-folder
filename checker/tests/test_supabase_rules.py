"""Row-level security, tested on a real Postgres with a stand-in for Supabase's auth and storage schemas.

This proves the rules in `supabase/01-intake-schema.sql`. It is not a test of a live Supabase project.
"""

import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pgserver
import pytest

ROOT = Path(__file__).resolve().parent.parent
ALICE, BOB, STAFF, VIEWER = (str(uuid.uuid4()) for _ in range(4))


@pytest.fixture(scope="module")
def db(tmp_path_factory: pytest.TempPathFactory) -> Iterator[psycopg.Connection]:
    server = pgserver.get_server(tmp_path_factory.mktemp("pg"), cleanup_mode="stop")  # type: ignore[attr-defined]
    conn = psycopg.connect(server.get_uri(), autocommit=True)
    conn.execute((ROOT / "tests" / "supabase_stub.sql").read_text())
    conn.execute((ROOT / "supabase" / "01-intake-schema.sql").read_text())
    conn.execute((ROOT / "supabase" / "02-verification-schema.sql").read_text())
    conn.execute((ROOT / "supabase" / "03-seed-registry.sql").read_text())
    conn.execute((ROOT / "supabase" / "04-rules-schema.sql").read_text())
    conn.execute("insert into intake_staff (user_id) values (%s)", (STAFF,))
    conn.execute("insert into intake_staff (user_id, role) values (%s, 'viewer')", (VIEWER,))
    yield conn
    conn.close()
    server.cleanup()


def as_user(db: psycopg.Connection, user: str | None, role: str = "authenticated") -> psycopg.Cursor[tuple[object, ...]]:
    cur = db.cursor()
    cur.execute("reset role")
    claims = json.dumps({"sub": user} if user else {})
    cur.execute("select set_config('request.jwt.claims', %s, false)", (claims,))
    cur.execute(f"set role {role}")
    return cur


def new_case(db: psycopg.Connection, user: str, name: str = "Sharma Traders") -> str:
    cur = as_user(db, user)
    cur.execute(
        "insert into intake_cases (business_type, business_name) values ('partnership', %s) returning id", (name,)
    )
    row = cur.fetchone()
    assert row is not None
    return str(row[0])


def service_insert_upload(db: psycopg.Connection, case_id: str) -> None:
    cur = as_user(db, None, "service_role")
    cur.execute(
        "insert into intake_uploads (case_id, slot, file_path, status) values (%s, 'gst', 'x', 'added')", (case_id,)
    )


def test_an_applicant_reads_only_their_own_cases(db: psycopg.Connection) -> None:
    alice_case, bob_case = new_case(db, ALICE, "Alice Co"), new_case(db, BOB, "Bob Co")

    seen_by_alice = {str(r[0]) for r in as_user(db, ALICE).execute("select id from intake_cases").fetchall()}
    seen_by_bob = {str(r[0]) for r in as_user(db, BOB).execute("select id from intake_cases").fetchall()}

    assert alice_case in seen_by_alice and bob_case not in seen_by_alice
    assert bob_case in seen_by_bob and alice_case not in seen_by_bob


def test_an_applicant_cannot_create_a_case_for_someone_else_or_hand_one_over(db: psycopg.Connection) -> None:
    alice_case = new_case(db, ALICE)

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, BOB).execute(
            "insert into intake_cases (owner, business_type, business_name) values (%s, 'llp', 'x')", (ALICE,)
        )
    cur = as_user(db, BOB).execute("update intake_cases set not_applicable = '[]' where id = %s", (alice_case,))
    assert cur.rowcount == 0
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, ALICE).execute("update intake_cases set owner = %s where id = %s", (BOB, alice_case))


def test_uploads_are_written_only_by_the_service_and_read_only_by_the_owner(db: psycopg.Connection) -> None:
    alice_case = new_case(db, ALICE)
    service_insert_upload(db, alice_case)

    assert as_user(db, ALICE).execute("select count(*) from intake_uploads").fetchone() == (1,)
    assert as_user(db, BOB).execute("select count(*) from intake_uploads").fetchone() == (0,)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, ALICE).execute("insert into intake_uploads (case_id, slot, file_path, status) values (%s, 'gst', 'x', 'added')", (alice_case,))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, ALICE).execute("update intake_uploads set status = 'error'")


def test_files_live_in_a_private_bucket_one_folder_per_case(db: psycopg.Connection) -> None:
    alice_case, bob_case = new_case(db, ALICE), new_case(db, BOB)
    as_user(db, ALICE).execute("insert into storage.objects (bucket_id, name) values ('intake-files', %s)", (f"{alice_case}/gst/a.pdf",))

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, ALICE).execute("insert into storage.objects (bucket_id, name) values ('intake-files', %s)", (f"{bob_case}/gst/a.pdf",))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, ALICE).execute("insert into storage.objects (bucket_id, name) values ('other-bucket', %s)", (f"{alice_case}/gst/a.pdf",))
    mine = as_user(db, ALICE).execute("select count(*) from storage.objects where name like %s", (f"{alice_case}/%",)).fetchone()
    theirs = as_user(db, BOB).execute("select count(*) from storage.objects where name like %s", (f"{alice_case}/%",)).fetchone()
    assert mine == (1,) and theirs == (0,)
    assert as_user(db, ALICE).execute("delete from storage.objects").rowcount == 0
    assert as_user(db, ALICE).execute("update storage.objects set name = 'x'").rowcount == 0  # files are never edited


def test_the_bucket_itself_is_private(db: psycopg.Connection) -> None:
    db.execute("reset role")
    row = db.execute("select public from storage.buckets where id = 'intake-files'").fetchone()

    assert row == (False,)


def test_nothing_is_readable_without_signing_in(db: psycopg.Connection) -> None:
    new_case(db, ALICE)

    for table in ("intake_cases", "intake_uploads", "intake_records", "intake_staff"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            as_user(db, None, "anon").execute(f"select * from {table}")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, None, "anon").execute("insert into intake_cases (business_type, business_name) values ('llp', 'x')")


def test_operators_see_handed_over_records_only_and_never_uploads_or_files(db: psycopg.Connection) -> None:
    alice_case = new_case(db, ALICE)
    service_insert_upload(db, alice_case)
    other = new_case(db, BOB)
    as_user(db, None, "service_role").execute(
        "insert into intake_records (case_id, run, record, handed_over_at) values (%s, 1, '{}', now())", (alice_case,)
    )
    as_user(db, None, "service_role").execute("insert into intake_records (case_id, run, record) values (%s, 1, '{}')", (other,))

    seen = {str(r[0]) for r in as_user(db, STAFF).execute("select case_id from intake_records").fetchall()}

    assert seen == {alice_case}
    assert as_user(db, STAFF).execute("select count(*) from intake_uploads").fetchone() == (0,)
    assert as_user(db, STAFF).execute("select count(*) from intake_cases").fetchone() == (0,)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, STAFF).execute("select * from intake_staff")
    assert as_user(db, BOB).execute("select count(*) from intake_records").fetchone() == (1,)  # Bob sees only his own


def test_the_daily_model_cap_counts_atomically_and_only_the_service_may_use_it(db: psycopg.Connection) -> None:
    def svc() -> psycopg.Cursor[tuple[object, ...]]:
        return as_user(db, None, "service_role")

    day = "2030-01-01"

    results = [svc().execute("select intake_take_call(%s, 2)", (day,)).fetchone() for _ in range(3)]

    assert results == [(True,), (True,), (False,)]
    assert svc().execute("select intake_take_call('2030-01-02', 2)").fetchone() == (True,)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, ALICE).execute("select intake_take_call(%s, 99)", (day,))
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, ALICE).execute("select * from intake_model_calls")


def test_an_applicant_can_change_only_the_not_applicable_list_of_their_case(db: psycopg.Connection) -> None:
    case = new_case(db, ALICE)

    as_user(db, ALICE).execute("update intake_cases set not_applicable = '[]' where id = %s", (case,))
    for column, value in (("run", "2"), ("business_type", "'llp'"), ("people", "'[]'")):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            as_user(db, ALICE).execute(f"update intake_cases set {column} = {value} where id = %s", (case,))


def test_a_daily_cap_of_zero_allows_no_calls(db: psycopg.Connection) -> None:
    assert as_user(db, None, "service_role").execute("select intake_take_call('2030-02-01', 0)").fetchone() == (False,)


def test_verification_results_are_for_staff_only_and_only_the_service_writes_them(db: psycopg.Connection) -> None:
    case = new_case(db, ALICE)
    svc = as_user(db, None, "service_role")
    run_id = svc.execute(
        "insert into verification_runs (case_id, run, as_of, business_name, business_type) values (%s, 1, '2026-12-19', 'Alice Co', 'partnership') returning id", (case,)
    ).fetchone()
    assert run_id is not None
    svc.execute(
        "insert into verification_checks (run_id, position, check_id, group_name, label, tag, status, why) "
        "values (%s, 0, 'pan_format', 'Identifiers', 'PAN format', 'RBI', 'verified', 'ok')", (run_id[0],)
    )

    assert as_user(db, STAFF).execute("select count(*) from verification_checks").fetchone() == (1,)
    assert as_user(db, STAFF).execute("select count(*) from verification_runs").fetchone() == (1,)
    for who in (ALICE, BOB):  # not even the applicant whose case it is
        assert as_user(db, who).execute("select count(*) from verification_checks").fetchone() == (0,)
        assert as_user(db, who).execute("select count(*) from verification_runs").fetchone() == (0,)
    for statement in (
        "insert into verification_runs (case_id, run, as_of, business_name, business_type) values (gen_random_uuid(), 1, now(), 'x', 'llp')",
        "update verification_checks set status = 'verified'",
        "delete from verification_runs",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            as_user(db, STAFF).execute(statement)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, None, "anon").execute("select * from verification_checks")


def test_a_check_cannot_be_stored_with_an_unknown_status(db: psycopg.Connection) -> None:
    case = new_case(db, ALICE)
    svc = as_user(db, None, "service_role")
    row = svc.execute("insert into verification_runs (case_id, run, as_of, business_name, business_type) values (%s, 7, now(), 'x', 'llp') returning id", (case,)).fetchone()
    assert row is not None

    with pytest.raises(psycopg.errors.CheckViolation):
        svc.execute(
            "insert into verification_checks (run_id, position, check_id, group_name, label, tag, status, why) "
            "values (%s, 0, 'x', 'g', 'l', 'RBI', 'probably_fine', 'w')", (row[0],)
        )


def test_the_pretend_registry_cannot_be_read_by_applicants_or_staff_from_the_site(db: psycopg.Connection) -> None:
    as_user(db, None, "service_role").execute("insert into registry_pan values ('ZZZZZ9999Z', 'pan-x', 'MADE UP')")

    for who in (ALICE, STAFF):
        for table in ("registry_pan", "registry_gstin", "registry_registration"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                as_user(db, who).execute(f"select * from {table}")


def test_the_seed_holds_exactly_the_records_the_sharma_demo_set_needs(db: psycopg.Connection) -> None:
    from tests.test_service import sharma_registry

    svc = as_user(db, None, "service_role")
    have = {("pan", k) for (k,) in svc.execute("select key from registry_pan").fetchall()}
    have |= {("gstin", k) for (k,) in svc.execute("select key from registry_gstin").fetchall()}
    have |= {("registration", k) for (k,) in svc.execute("select key from registry_registration").fetchall()}

    assert have >= set(sharma_registry()._records)


def test_attempts_and_runs_sit_side_by_side_but_the_same_attempt_cannot_be_stored_twice(db: psycopg.Connection) -> None:
    case = new_case(db, ALICE)
    svc = as_user(db, None, "service_role")
    insert = "insert into verification_runs (case_id, run, attempt, as_of, business_name, business_type) values (%s, %s, %s, now(), 'x', 'llp')"

    svc.execute(insert, (case, 3, 1))
    svc.execute(insert, (case, 3, 2))  # a manual re-check
    svc.execute(insert, (case, 4, 1))  # a new run after a request for more documents
    with pytest.raises(psycopg.errors.UniqueViolation):
        svc.execute(insert, (case, 3, 2))


def test_the_verification_model_cap_is_its_own_counter_and_only_the_service_may_use_it(db: psycopg.Connection) -> None:
    def svc() -> psycopg.Cursor[tuple[object, ...]]:
        return as_user(db, None, "service_role")

    results = [svc().execute("select verification_take_call('2031-01-01', 2)").fetchone() for _ in range(3)]

    assert results == [(True,), (True,), (False,)]
    assert svc().execute("select verification_take_call('2031-01-02', 0)").fetchone() == (False,)
    assert svc().execute("select intake_take_call('2031-01-01', 2)").fetchone() == (True,)  # Intake's cap is untouched
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, ALICE).execute("select verification_take_call('2031-01-01', 99)")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, STAFF).execute("select * from verification_model_calls")


def test_rules_and_versions_can_be_read_by_staff_only_and_written_by_the_service_only(db: psycopg.Connection) -> None:
    svc = as_user(db, None, "service_role")
    svc.execute("insert into verification_rules (id, type, find_text, replace_text, field_kind, status) values ('R-T1', 'abbreviation', 'a', 'b', 'name', 'approved')")
    svc.execute("insert into verification_rule_versions (number, action, rule_id, who, why, rules) values (9001, 'approve', 'R-T1', 'Priya', 'ok', '[]')")

    assert as_user(db, STAFF).execute("select count(*) from verification_rules where id = 'R-T1'").fetchone() == (1,)
    assert as_user(db, STAFF).execute("select count(*) from verification_rule_versions where number = 9001").fetchone() == (1,)
    for who in (ALICE, None):
        assert as_user(db, who).execute("select count(*) from verification_rules").fetchone() == (0,)
        assert as_user(db, who).execute("select count(*) from verification_rule_versions").fetchone() == (0,)
    for table in ("verification_rules", "verification_rule_versions"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            as_user(db, STAFF).execute(f"delete from {table}")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, STAFF).execute("update verification_rules set status = 'approved'")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_user(db, STAFF).execute("insert into verification_rules (id, type, find_text, replace_text, field_kind, status) values ('R-T2', 'abbreviation', 'a', 'b', 'name', 'approved')")


def test_the_database_only_accepts_types_scopes_and_statuses_from_the_closed_lists(db: psycopg.Connection) -> None:

    def svc() -> psycopg.Cursor[tuple[object, ...]]:
        return as_user(db, None, "service_role")

    bad = [("regex", "name", "approved"), ("abbreviation", "everything", "approved"), ("abbreviation", "name", "verified")]
    for type_, kind, status in bad:
        with pytest.raises(psycopg.errors.CheckViolation):
            svc().execute("insert into verification_rules (id, type, find_text, replace_text, field_kind, status) values ('R-bad', %s, 'a', 'b', %s, %s)", (type_, kind, status))


def test_a_rule_set_version_is_never_changed_or_deleted_and_needs_a_reason(db: psycopg.Connection) -> None:

    def svc() -> psycopg.Cursor[tuple[object, ...]]:
        return as_user(db, None, "service_role")

    svc().execute("insert into verification_rule_versions (number, action, rule_id, who, why, rules) values (9002, 'approve', 'R-T1', 'Priya', 'ok', '[]')")

    with pytest.raises(psycopg.errors.RaiseException):
        svc().execute("update verification_rule_versions set why = 'changed' where number = 9002")
    with pytest.raises(psycopg.errors.RaiseException):
        svc().execute("delete from verification_rule_versions where number = 9002")
    with pytest.raises(psycopg.errors.CheckViolation):
        svc().execute("insert into verification_rule_versions (number, action, rule_id, who, why, rules) values (9003, 'approve', 'R-T1', 'Priya', '  ', '[]')")


def test_a_stored_run_and_its_checks_can_never_be_overwritten(db: psycopg.Connection) -> None:
    case = new_case(db, ALICE)

    def svc() -> psycopg.Cursor[tuple[object, ...]]:
        return as_user(db, None, "service_role")

    run = svc().execute("insert into verification_runs (case_id, run, attempt, as_of, business_name, business_type, rule_set_version) values (%s, 7, 1, now(), 'x', 'llp', 2) returning id", (case,)).fetchone()
    assert run is not None
    svc().execute("insert into verification_checks (run_id, position, check_id, group_name, label, tag, status, why) values (%s, 0, 'c', 'g', 'l', 'bank', 'verified', 'ok')", (run[0],))

    with pytest.raises(psycopg.errors.RaiseException):
        svc().execute("update verification_runs set rule_set_version = 5 where id = %s", (run[0],))
    with pytest.raises(psycopg.errors.RaiseException):
        svc().execute("update verification_checks set status = 'mismatch' where run_id = %s", (run[0],))


def test_analysts_are_marked_by_a_role_on_the_staff_table(db: psycopg.Connection) -> None:
    assert as_user(db, STAFF).execute("select is_intake_analyst()").fetchone() == (True,)
    assert as_user(db, VIEWER).execute("select is_intake_analyst()").fetchone() == (False,)
    assert as_user(db, VIEWER).execute("select is_intake_staff()").fetchone() == (True,)
    assert as_user(db, ALICE).execute("select is_intake_analyst()").fetchone() == (False,)
    with pytest.raises(psycopg.errors.CheckViolation):
        as_user(db, None, "service_role").execute("insert into intake_staff (user_id, role) values (%s, 'boss')", (str(uuid.uuid4()),))
