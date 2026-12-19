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

from ..verification import RegistryRecord, SourceUnavailable, VerificationResult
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
            headers={"apikey": self._key, "Authorization": f"Bearer {self._key}"},
            json={"d": day, "lim": limit},
        )
        reply.raise_for_status()
        return bool(reply.json())


class SupabaseStore:
    def __init__(
        self, url: str, anon_key: str, service_key: str, user_jwt: str, client: httpx.Client | None = None
    ) -> None:
        self._url, self._anon, self._service, self._user = url.rstrip("/"), anon_key, service_key, user_jwt
        self._http = client or httpx.Client(timeout=30)

    def _as_user(self) -> dict[str, str]:
        return {"apikey": self._anon, "Authorization": f"Bearer {self._user}"}

    def _as_service(self) -> dict[str, str]:
        return {"apikey": self._service, "Authorization": f"Bearer {self._service}"}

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
            r["id"], r["business_type"], r["business_name"], tuple(r["people"]), tuple(r.get("not_applicable") or ()), r["run"]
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

    def save_verification(self, case: Case, result: VerificationResult) -> int:
        # A re-check is a new attempt kept beside the old ones: nothing is updated or deleted.
        old = self._rows("verification_runs", f"case_id=eq.{case.id}&run=eq.{case.run}&select=attempt")
        attempt = max((int(r["attempt"]) for r in old), default=0) + 1
        reply = self._http.post(
            f"{self._url}/rest/v1/verification_runs",
            headers={**self._as_service(), "Prefer": "return=representation"},
            json={
                "case_id": case.id, "run": case.run, "attempt": attempt, "as_of": result.as_of.isoformat(),
                "business_name": case.business_name, "business_type": case.business_type, "model_step": result.model_step,
                "rule_set_version": result.rule_set_version, "declared_people": [p["name"] for p in case.people],
                "flags": [dataclasses.asdict(f) for f in result.flags],
            },
        )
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
                headers={"apikey": self._key, "Authorization": f"Bearer {self._key}"},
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
