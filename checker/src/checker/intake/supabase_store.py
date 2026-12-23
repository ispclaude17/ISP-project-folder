"""The store backed by Supabase, over plain HTTP.

Two kinds of key, kept apart on purpose:
- the applicant's own token (with the public anon key) reads the case and the file, so the database's row-level
  security decides what they may see;
- the service key writes readings and records and counts uploads. It lives only on the server.
"""

import dataclasses
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from ..verification.decisions import Decision, DecisionConflict, StoredDecision
from ..verification.letters import Letter, StoredLetter
from ..verification.mail import STALE_SECONDS
from ..verification.tiers import Tier
from ..verification import RegistryRecord, SourceUnavailable, VerificationResult
from .keys import key_headers
from .service import Case, ServiceError, StoredUpload


def verify_user(url: str, anon_key: str, user_jwt: str, client: httpx.Client | None = None) -> str:
    http = client or httpx.Client(timeout=10)
    reply = http.get(f"{url}/auth/v1/user", headers={"apikey": anon_key, "Authorization": f"Bearer {user_jwt}"})
    if reply.status_code != 200 or "id" not in reply.json():
        raise ServiceError("please sign in again", 401)
    return str(reply.json()["id"])


class SupabaseCounter:
    """The daily model-call cap, kept in one atomic database counter."""

    def __init__(self, url: str, service_key: str, client: httpx.Client | None = None, rpc: str = "intake_take_call") -> None:
        self._url, self._key, self._http, self._rpc = url, service_key, client or httpx.Client(timeout=10), rpc

    def take(self, day: str, limit: int) -> bool:
        reply = self._http.post(
            f"{self._url}/rest/v1/rpc/{self._rpc}",
            headers=key_headers(self._key),
            json={"d": day, "lim": limit},
        )
        reply.raise_for_status()
        return bool(reply.json())


def _stored_letter(r: dict[str, Any]) -> StoredLetter:
    return StoredLetter(str(r["id"]), str(r["decision_id"]), int(r["run"]), str(r["created_at"]), str(r["outcome"]), str(r.get("status", "waiting")))


class SupabaseDecisions:
    """Decisions, tiers and runs for operators and the agent: the service key only. Rows are only ever added."""

    def __init__(self, url: str, service_key: str, client: httpx.Client | None = None) -> None:
        self._url, self._http = url.rstrip("/"), client or httpx.Client(timeout=15)
        self._headers = key_headers(service_key)

    def _rows(self, table: str, query: str) -> list[dict[str, Any]]:
        reply = self._http.get(f"{self._url}/rest/v1/{table}?{query}", headers=self._headers)
        reply.raise_for_status()
        rows: list[dict[str, Any]] = reply.json()
        return rows

    def handed_over(self, case_id: str, run: int) -> bool:
        return bool(self._rows("intake_records", f"case_id=eq.{case_id}&run=eq.{run}&handed_over_at=not.is.null&select=id"))

    def tier_of_run(self, case_id: str, run: int) -> str | None:
        rows = self._rows("verification_runs", f"case_id=eq.{case_id}&run=eq.{run}&select=tier&order=attempt.desc&limit=1")
        return str(rows[0]["tier"]) if rows else None

    def current_run(self, case_id: str) -> int:
        return int(self._rows("intake_cases", f"id=eq.{case_id}&select=run")[0]["run"])

    def decisions(self, case_id: str) -> list[StoredDecision]:
        rows = self._rows("verification_decisions", f"case_id=eq.{case_id}&select=id,run,decision,decided_by,auto,tier,reason,created_at&order=created_at.asc")
        return [StoredDecision(Decision(r["decision"], r["decided_by"], bool(r["auto"]), r["tier"], r["reason"], int(r["run"]), str(r["id"])), str(r["created_at"])) for r in rows]

    def save_decision(self, case_id: str, d: Decision) -> str:
        reply = self._http.post(f"{self._url}/rest/v1/verification_decisions", headers={**self._headers, "Prefer": "return=representation"}, json={
            "case_id": case_id, "run": d.run, "decision": d.decision, "decided_by": d.by, "auto": d.auto, "tier": d.tier, "reason": d.reason})
        if reply.status_code == 409:  # the database allows one automatic and one operator Decision per Run
            raise DecisionConflict
        reply.raise_for_status()
        return str(reply.json()[0]["id"])

    # ---- Letters (ADR 0010): the Outbox ----------------------------------------------------------------------

    def case_contact(self, case_id: str) -> tuple[str, str]:
        row = self._rows("intake_cases", f"id=eq.{case_id}&select=business_name,contact_email")[0]
        return str(row["business_name"]), str(row.get("contact_email") or "")

    def previous_letter(self, case_id: str) -> StoredLetter | None:
        rows = self._rows("letters", f"case_id=eq.{case_id}&select=id,decision_id,run,created_at,outcome,status&order=created_at.desc&limit=1")
        return _stored_letter(rows[0]) if rows else None

    def save_letter(self, case_id: str, letter: Letter) -> StoredLetter | None:
        reply = self._http.post(f"{self._url}/rest/v1/letters", headers={**self._headers, "Prefer": "return=representation"}, json={
            "case_id": case_id, "decision_id": letter.decision_id, "run": letter.run, "outcome": letter.outcome, "to_email": letter.to_email,
            "subject": letter.subject, "body_text": letter.body_text, "body_html": letter.body_html, "replaces": letter.replaces,
            "wording": letter.wording, "wording_note": letter.wording_note, "status": "sending", "claims": 1})  # claimed by whoever writes it, so a flush cannot send it at the same time
        if reply.status_code == 409:  # this Decision already has its Letter
            return None
        reply.raise_for_status()
        return _stored_letter(reply.json()[0])

    def mark_letter(self, letter_id: str, status: str, attempts: int = 0, error: str | None = None) -> None:
        now = datetime.now(UTC).isoformat()
        body: dict[str, Any] = {"status": status, "attempts": attempts, "last_error": error, "status_at": now}
        if status == "sent":
            body["sent_at"] = now
        reply = self._http.patch(f"{self._url}/rest/v1/letters?id=eq.{letter_id}", headers=self._headers, json=body)
        reply.raise_for_status()

    def due_letter_ids(self) -> list[str]:
        rows = self._rows("letters", "status=in.(waiting,sending)&select=id&order=created_at.asc")
        return [str(r["id"]) for r in rows]

    def claim_letter(self, letter_id: str, from_statuses: tuple[str, ...], stale_sending: bool) -> tuple[StoredLetter, Letter] | None:
        """Take a Letter to send it. A compare-and-swap on its claim count: of two takers at once, only one wins."""
        rows = self._rows("letters", f"id=eq.{letter_id}&select=*")
        if not rows:
            return None
        r = rows[0]
        stale = datetime.now(UTC) - datetime.fromisoformat(str(r["status_at"])) > timedelta(seconds=STALE_SECONDS)
        if not (r["status"] in from_statuses or (stale_sending and r["status"] == "sending" and stale)):
            return None
        reply = self._http.patch(
            f"{self._url}/rest/v1/letters?id=eq.{letter_id}&claims=eq.{int(r['claims'])}", headers={**self._headers, "Prefer": "return=representation"},
            json={"status": "sending", "claims": int(r["claims"]) + 1, "status_at": datetime.now(UTC).isoformat()})
        reply.raise_for_status()
        won = reply.json()
        if not won:
            return None
        return _stored_letter(won[0]), Letter(str(r["decision_id"]), int(r["run"]), str(r["outcome"]), str(r["to_email"]), str(r["subject"]),
                                              str(r["body_text"]), str(r["body_html"]), r["replaces"], str(r.get("wording", "template")), r.get("wording_note"))

    def start_new_run(self, case_id: str, from_run: int) -> None:
        # conditional: two decisions at once cannot open two runs
        reply = self._http.patch(f"{self._url}/rest/v1/intake_cases?id=eq.{case_id}&run=eq.{from_run}", headers=self._headers, json={"run": from_run + 1})
        reply.raise_for_status()


class SupabaseStore:
    def __init__(
        self, url: str, anon_key: str, service_key: str, user_jwt: str, client: httpx.Client | None = None
    ) -> None:
        self._url, self._anon, self._service, self._user = url.rstrip("/"), anon_key, service_key, user_jwt
        self._http = client or httpx.Client(timeout=30)

    def _as_user(self) -> dict[str, str]:
        return {"apikey": self._anon, "Authorization": f"Bearer {self._user}"}

    def _as_service(self) -> dict[str, str]:
        return key_headers(self._service)

    @property
    def _decisions(self) -> SupabaseDecisions:
        return SupabaseDecisions(self._url, self._service, self._http)

    def tier_of_run(self, case_id: str, run: int) -> str | None:
        return self._decisions.tier_of_run(case_id, run)

    def current_run(self, case_id: str) -> int:
        return self._decisions.current_run(case_id)

    def decisions(self, case_id: str) -> list[StoredDecision]:
        return self._decisions.decisions(case_id)

    def save_decision(self, case_id: str, d: Decision) -> str:
        return self._decisions.save_decision(case_id, d)

    def case_contact(self, case_id: str) -> tuple[str, str]:
        return self._decisions.case_contact(case_id)

    def previous_letter(self, case_id: str) -> StoredLetter | None:
        return self._decisions.previous_letter(case_id)

    def save_letter(self, case_id: str, letter: Letter) -> StoredLetter | None:
        return self._decisions.save_letter(case_id, letter)

    def mark_letter(self, letter_id: str, status: str, attempts: int = 0, error: str | None = None) -> None:
        self._decisions.mark_letter(letter_id, status, attempts, error)

    def start_new_run(self, case_id: str, from_run: int) -> None:
        self._decisions.start_new_run(case_id, from_run)

    def _rows(self, table: str, query: str) -> list[dict[str, Any]]:
        reply = self._http.get(f"{self._url}/rest/v1/{table}?{query}", headers=self._as_service())
        reply.raise_for_status()
        rows: list[dict[str, Any]] = reply.json()
        return rows

    def get_case(self, case_id: str) -> Case | None:
        reply = self._http.get(f"{self._url}/rest/v1/intake_cases?id=eq.{case_id}&select=*", headers=self._as_user())
        rows = reply.json() if reply.status_code == 200 else []
        if not rows:
            return None
        r = rows[0]
        return Case(
            r["id"], r["business_type"], r["business_name"], tuple(r["people"]), tuple(r.get("not_applicable") or ()), r["run"],
            r.get("contact_email") or "",
        )

    def download(self, path: str) -> bytes:
        reply = self._http.get(f"{self._url}/storage/v1/object/authenticated/intake-files/{path}", headers=self._as_user())
        if reply.status_code != 200:
            raise ServiceError("file not found", 404)
        return reply.content

    def uploads_in_last_hour(self, case_id: str) -> int:
        since = (datetime.now(UTC) - timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        return len(self._rows("intake_uploads", f"case_id=eq.{case_id}&created_at=gte.{since}&select=id"))

    def list_uploads(self, case_id: str) -> list[StoredUpload]:
        rows = self._rows(
            "intake_uploads",
            f"case_id=eq.{case_id}&order=created_at.asc&select=slot,file_path,file_hash,status,error_code,reading",
        )
        return [StoredUpload(r["slot"], r["file_path"], r["file_hash"], r["status"], r["error_code"], r["reading"]) for r in rows]

    def save_upload(self, case_id: str, upload: StoredUpload) -> None:
        reply = self._http.post(
            f"{self._url}/rest/v1/intake_uploads",
            headers=self._as_service(),
            json={
                "case_id": case_id, "slot": upload.slot, "file_path": upload.file_path, "file_hash": upload.file_hash,
                "status": upload.status, "error_code": upload.error_code, "reading": upload.reading,
            },
        )
        reply.raise_for_status()

    def handed_over(self, case_id: str, run: int) -> bool:
        return bool(self._rows("intake_records", f"case_id=eq.{case_id}&run=eq.{run}&handed_over_at=not.is.null&select=id"))

    def save_record(self, case_id: str, run: int, record: dict[str, Any]) -> None:
        reply = self._http.post(
            f"{self._url}/rest/v1/intake_records",
            headers=self._as_service(),
            json={"case_id": case_id, "run": run, "record": record, "handed_over_at": datetime.now(UTC).isoformat()},
        )
        if reply.status_code == 409:  # this run was already handed over (double click)
            return
        reply.raise_for_status()

    def save_verification(self, case: Case, result: VerificationResult, tier: Tier) -> int:
        # A re-check is a new attempt kept beside the old ones: nothing is updated or deleted.
        for _ in range(2):  # a clash with a simultaneous re-check (409) is retried once with the next number
            old = self._rows("verification_runs", f"case_id=eq.{case.id}&run=eq.{case.run}&select=attempt")
            attempt = max((int(r["attempt"]) for r in old), default=0) + 1
            reply = self._http.post(
                f"{self._url}/rest/v1/verification_runs",
                headers={**self._as_service(), "Prefer": "return=representation"},
                json={
                    "case_id": case.id, "run": case.run, "attempt": attempt, "as_of": result.as_of.isoformat(),
                    "business_name": case.business_name, "business_type": case.business_type, "model_step": result.model_step,
                    "rule_set_version": result.rule_set_version, "declared_people": [p["name"] for p in case.people], "contact_email": case.contact_email,
                    "tier": tier.name, "tier_reasons": list(tier.reasons),
                    "flags": [dataclasses.asdict(f) for f in result.flags],
                },
            )
            if reply.status_code != 409:
                break
        reply.raise_for_status()
        run_id = reply.json()[0]["id"]
        rows = [
            {
                "run_id": run_id, "position": i, "check_id": c.id, "group_name": c.group, "label": c.label, "tag": c.tag,
                "status": c.status, "why": c.why, "values": c.values, "similarity": c.similarity,
                "citations": [dataclasses.asdict(x) for x in c.citations], "partly": c.partly_confirmed,
                "retries": c.retries, "model_flag": c.model_flag, "applied_rules": [dataclasses.asdict(a) for a in c.applied_rules],
            }
            for i, c in enumerate(result.checks)
        ]
        reply = self._http.post(f"{self._url}/rest/v1/verification_checks", headers=self._as_service(), json=rows)
        reply.raise_for_status()
        return attempt


class SupabaseRegistry:
    """The pretend registry (made-up records), read with the service key only."""

    _TABLES = {"pan": "registry_pan", "gstin": "registry_gstin", "registration": "registry_registration"}

    def __init__(self, url: str, service_key: str, client: httpx.Client | None = None) -> None:
        self._url, self._key, self._http = url.rstrip("/"), service_key, client or httpx.Client(timeout=10)

    def lookup(self, source: str, key: str) -> RegistryRecord | None:
        try:
            reply = self._http.get(
                f"{self._url}/rest/v1/{self._TABLES[source]}",
                params={"key": f"eq.{key}", "select": "*"},
                headers=key_headers(self._key),
            )
        except httpx.HTTPError as err:
            raise SourceUnavailable from err
        if reply.status_code >= 500:
            raise SourceUnavailable
        reply.raise_for_status()
        rows = reply.json()
        if not rows:
            return None
        r = rows[0]
        return RegistryRecord(source, r["key"], r["record_id"], r["name"], r.get("address"))


class ServiceStore(SupabaseStore):
    """A SupabaseStore with no applicant behind it, for re-checking waiting applications on an analyst's action."""

    def __init__(self, url: str, service_key: str, client: httpx.Client | None = None) -> None:
        super().__init__(url, "", service_key, "", client)

    def _as_user(self) -> dict[str, str]:
        return self._as_service()
