"""Rules and rule set versions in Supabase, written with the service key only. Versions are insert-only."""

from datetime import datetime
from typing import Any

import httpx

from ..intake.keys import key_headers
from ..intake.service import ServiceError
from .lifecycle import Analyst, BookState, StoredCheck, StoredRun, Version, as_json
from .rules import Rule


def _rule(row: dict[str, Any]) -> Rule:
    return Rule(
        row["id"], row["type"], row.get("find_text", row.get("find", "")), row.get("replace_text", row.get("replace", "")), row["field_kind"],
        row["business_type"], row["approver"], row["status"], row.get("reason", ""), int(row.get("cases", 0)),
        frozenset(row.get("source_analysts", [])), tuple(row.get("approver_ids", [])), tuple(row.get("approver_names", [])),
    )


def _row(rule: Rule) -> dict[str, Any]:
    d = as_json(rule)
    d["find_text"], d["replace_text"] = d.pop("find"), d.pop("replace")
    return d


class SupabaseRuleRepo:
    def __init__(self, url: str, service_key: str, client: httpx.Client | None = None) -> None:
        self._url, self._http = url.rstrip("/"), client or httpx.Client(timeout=15)
        self._headers = key_headers(service_key)
        self._base_rules: dict[str, Rule] = {}
        self._base_versions = 0

    def load(self) -> BookState:
        def get(table: str, order: str) -> list[dict[str, Any]]:
            reply = self._http.get(f"{self._url}/rest/v1/{table}?select=*&order={order}", headers=self._headers)
            reply.raise_for_status()
            rows: list[dict[str, Any]] = reply.json()
            return rows

        rules = {r["id"]: _rule(r) for r in get("verification_rules", "created_at")}
        versions = [
            Version(int(v["number"]), v["action"], v["rule_id"], v["who"], datetime.fromisoformat(v["at"]), v["why"], tuple(_rule(r) for r in v["rules"]))
            for v in get("verification_rule_versions", "number")
        ]
        self._base_rules, self._base_versions = dict(rules), len(versions)  # what this request started from
        return BookState(rules, versions)

    def save(self, state: BookState) -> None:
        """Write only what this request changed. A new rule or version is a plain insert, so a clash with a concurrent
        request fails loudly (409) instead of replacing the other analyst's row."""
        new = [r for i, r in state.rules.items() if i not in self._base_rules]
        changed = [r for i, r in state.rules.items() if i in self._base_rules and self._base_rules[i] != r]
        if new:
            self._post("verification_rules", [_row(r) for r in new], {})
        if changed:
            self._post("verification_rules?on_conflict=id", [_row(r) for r in changed], {"Prefer": "resolution=merge-duplicates"})
        added = [v for v in state.versions if v.number > self._base_versions]
        if added:
            self._post("verification_rule_versions", [
                {"number": v.number, "action": v.action, "rule_id": v.rule_id, "who": v.who, "at": v.at.isoformat(), "why": v.why,
                 "rules": [_row(r) for r in v.rules]} for v in added], {})
        self._base_rules, self._base_versions = dict(state.rules), len(state.versions)

    def _post(self, path: str, rows: list[dict[str, Any]], prefer: dict[str, str]) -> None:
        reply = self._http.post(f"{self._url}/rest/v1/{path}", headers={**self._headers, **prefer}, json=rows)
        reply.raise_for_status()


def analyst_for(url: str, anon_key: str, service_key: str, token: str, client: httpx.Client) -> Analyst:
    """Who is this token, and are they staff? The role is read from the staff table with the service key."""
    url = url.rstrip("/")
    who = client.get(f"{url}/auth/v1/user", headers={"apikey": anon_key, "Authorization": f"Bearer {token}"})
    if who.status_code != 200 or "id" not in who.json():
        raise ServiceError("please sign in again", 401)
    user = who.json()
    staff = client.get(f"{url}/rest/v1/intake_staff?user_id=eq.{user['id']}&select=role", headers=key_headers(service_key))
    staff.raise_for_status()
    rows = staff.json()
    if not rows:
        raise ServiceError("this account is not on the staff list", 403)
    return Analyst(str(user["id"]), str(user.get("email", "staff")).split("@")[0], str(rows[0]["role"]))


PAGE = 1000  # Supabase returns at most this many rows a request


def _all(client: httpx.Client, url: str, headers: dict[str, str]) -> list[dict[str, Any]]:
    """Every row, page by page, so a replay never silently covers only the first 1,000."""
    rows: list[dict[str, Any]] = []
    while True:
        reply = client.get(f"{url}&order=id&limit={PAGE}&offset={len(rows)}", headers=headers)
        reply.raise_for_status()
        page: list[dict[str, Any]] = reply.json()
        rows += page
        if len(page) < PAGE:
            return rows


def load_stored_runs(url: str, service_key: str, client: httpx.Client) -> list[StoredRun]:
    headers = key_headers(service_key)
    base = url.rstrip("/") + "/rest/v1"
    runs = _all(client, f"{base}/verification_runs?select=id,case_id,business_type,planted,declared_people,handled_by", headers)
    checks = _all(client, f"{base}/verification_checks?select=id,run_id,check_id,status,values", headers)
    by_run: dict[str, list[StoredCheck]] = {}
    for c in checks:
        by_run.setdefault(c["run_id"], []).append(StoredCheck(c["check_id"], c["status"], c["values"] or {}))
    return [
        StoredRun(r["id"], r["case_id"], r["business_type"], bool(r["planted"]), tuple(r["declared_people"] or ()), frozenset(r["handled_by"] or ()),
                  tuple(by_run.get(r["id"], [])))
        for r in runs
    ]


def load_waiting_runs(url: str, service_key: str, client: httpx.Client) -> list[tuple[int, StoredRun]]:
    """The latest attempt of each case's current run, with its run number. Whether it is decided is checked later."""
    headers = key_headers(service_key)
    base = url.rstrip("/") + "/rest/v1"
    current = {c["id"]: c["run"] for c in _all(client, f"{base}/intake_cases?select=id,run", headers)}
    latest: dict[str, dict[str, Any]] = {}
    for r in _all(client, f"{base}/verification_runs?select=id,case_id,run,attempt", headers):
        if r["run"] == current.get(r["case_id"]) and r["attempt"] > latest.get(r["case_id"], {}).get("attempt", 0):
            latest[r["case_id"]] = r
    stored = {s.run_id: s for s in load_stored_runs(url, service_key, client)}
    return [(int(r["run"]), stored[r["id"]]) for r in latest.values() if r["id"] in stored]
