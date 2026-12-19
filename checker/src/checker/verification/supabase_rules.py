"""Rules and rule set versions in Supabase, written with the service key only. Versions are insert-only."""

from datetime import datetime
from typing import Any

import httpx

from ..intake.service import ServiceError
from .lifecycle import Analyst, BookState, StoredCheck, StoredRun, Version, as_json
from .rules import Rule


def _rule(row: dict[str, Any]) -> Rule:
    return Rule(
        row["id"], row["type"], row.get("find_text", row.get("find", "")), row.get("replace_text", row.get("replace", "")), row["field_kind"],
        row["business_type"], row["approver"], row["status"], row.get("reason", ""), int(row.get("cases", 0)),
        frozenset(row.get("source_analysts", [])), tuple(row.get("approver_ids", [])),
    )


def _row(rule: Rule) -> dict[str, Any]:
    d = as_json(rule)
    d["find_text"], d["replace_text"] = d.pop("find"), d.pop("replace")
    return d


class SupabaseRuleRepo:
    def __init__(self, url: str, service_key: str, client: httpx.Client | None = None) -> None:
        self._url, self._http = url.rstrip("/"), client or httpx.Client(timeout=15)
        self._headers = {"apikey": service_key, "Authorization": f"Bearer {service_key}"}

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
        return BookState(rules, versions)

    def save(self, state: BookState) -> None:
        if state.rules:
            reply = self._http.post(
                f"{self._url}/rest/v1/verification_rules?on_conflict=id",
                headers={**self._headers, "Prefer": "resolution=merge-duplicates"}, json=[_row(r) for r in state.rules.values()],
            )
            reply.raise_for_status()
        if state.versions:
            reply = self._http.post(
                f"{self._url}/rest/v1/verification_rule_versions?on_conflict=number",
                headers={**self._headers, "Prefer": "resolution=ignore-duplicates"},
                json=[{"number": v.number, "action": v.action, "rule_id": v.rule_id, "who": v.who, "at": v.at.isoformat(), "why": v.why,
                       "rules": [_row(r) for r in v.rules]} for v in state.versions],
            )
            reply.raise_for_status()


def analyst_for(url: str, anon_key: str, service_key: str, token: str, client: httpx.Client) -> Analyst:
    """Who is this token, and are they staff? The role is read from the staff table with the service key."""
    url = url.rstrip("/")
    who = client.get(f"{url}/auth/v1/user", headers={"apikey": anon_key, "Authorization": f"Bearer {token}"})
    if who.status_code != 200 or "id" not in who.json():
        raise ServiceError("please sign in again", 401)
    user = who.json()
    staff = client.get(f"{url}/rest/v1/intake_staff?user_id=eq.{user['id']}&select=role", headers={"apikey": service_key, "Authorization": f"Bearer {service_key}"})
    staff.raise_for_status()
    rows = staff.json()
    if not rows:
        raise ServiceError("this account is not on the staff list", 403)
    return Analyst(str(user["id"]), str(user.get("email", "staff")).split("@")[0], str(rows[0]["role"]))


def load_stored_runs(url: str, service_key: str, client: httpx.Client) -> list[StoredRun]:
    headers = {"apikey": service_key, "Authorization": f"Bearer {service_key}"}
    base = url.rstrip("/") + "/rest/v1"
    runs = client.get(f"{base}/verification_runs?select=id,case_id,business_type,planted,declared_people,handled_by", headers=headers)
    checks = client.get(f"{base}/verification_checks?select=run_id,check_id,status,values", headers=headers)
    runs.raise_for_status()
    checks.raise_for_status()
    by_run: dict[str, list[StoredCheck]] = {}
    for c in checks.json():
        by_run.setdefault(c["run_id"], []).append(StoredCheck(c["check_id"], c["status"], c["values"] or {}))
    return [
        StoredRun(r["id"], r["case_id"], r["business_type"], bool(r["planted"]), tuple(r["declared_people"] or ()), frozenset(r["handled_by"] or ()),
                  tuple(by_run.get(r["id"], [])))
        for r in runs.json()
    ]
