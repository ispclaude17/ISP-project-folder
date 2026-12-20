"""A small local stand-in for the parts of Supabase these sites use: sign-up and sign-in, the REST tables, and file storage.

It is NOT Supabase. The database underneath is a real Postgres (pgserver) running the project's own SQL files, so row-level
security is the real thing; only the HTTP layer (accounts, a subset of the REST query language, file storage) is written here.
Made-up data and demo accounts only, never to be exposed to a network.
"""

import base64
import hashlib
import hmac
import json
import re
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, unquote, urlparse

import psycopg
from psycopg import sql

SECRET = b"local-demo-secret-not-for-real-use"
RESERVED = {"select", "order", "limit", "offset", "on_conflict", "columns"}
NAME = re.compile(r"^[a-z_][a-z0-9_]*$")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_jwt(claims: dict[str, Any]) -> str:
    head, body = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()), _b64(json.dumps(claims).encode())
    sig = hmac.new(SECRET, f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{_b64(sig)}"


def read_jwt(token: str) -> dict[str, Any] | None:
    try:
        head, body, sig = token.split(".")
        good = _b64(hmac.new(SECRET, f"{head}.{body}".encode(), hashlib.sha256).digest())
        claims: dict[str, Any] = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except ValueError:
        return None
    if not hmac.compare_digest(sig, good) or claims.get("exp", 1 << 40) < time.time():
        return None
    return claims


ANON_KEY = make_jwt({"role": "anon", "iss": "local-demo"})
SERVICE_KEY = make_jwt({"role": "service_role", "iss": "local-demo"})


class Rejected(Exception):
    def __init__(self, status: int, body: dict[str, Any]) -> None:
        self.status, self.body = status, body


class Accounts:
    def __init__(self) -> None:
        self.users: dict[str, dict[str, str]] = {}

    def add(self, email: str, password: str) -> dict[str, str]:
        email = email.strip().lower()
        if email in self.users:
            raise Rejected(422, {"code": 422, "error_code": "user_already_exists", "msg": "User already registered"})
        user = {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, email)), "email": email, "password": password}
        self.users[email] = user
        return user

    def session(self, user: dict[str, str]) -> dict[str, Any]:
        claims = {"sub": user["id"], "email": user["email"], "role": "authenticated", "aud": "authenticated", "exp": int(time.time()) + 3600}
        public = {"id": user["id"], "email": user["email"], "aud": "authenticated", "role": "authenticated", "app_metadata": {}, "user_metadata": {},
                  "created_at": "2026-01-01T00:00:00Z"}
        return {"access_token": make_jwt(claims), "token_type": "bearer", "expires_in": 3600, "expires_at": claims["exp"],
                "refresh_token": _b64(f"{user['email']}|{time.time()}".encode()), "user": public}

    def by_refresh(self, token: str) -> dict[str, str]:
        try:
            email = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)).decode().split("|")[0]
            return self.users[email]
        except (ValueError, KeyError):
            raise Rejected(400, {"error": "invalid_grant", "error_description": "Invalid Refresh Token"}) from None


class Database:
    def __init__(self, uri: str) -> None:
        self.uri = uri
        self._types: dict[str, dict[str, str]] = {}
        self._pk: dict[str, list[str]] = {}

    def admin(self) -> psycopg.Connection:
        return psycopg.connect(self.uri, autocommit=True)

    def columns(self, table: str) -> dict[str, str]:
        if table not in self._types:
            if not NAME.match(table):
                raise Rejected(404, {"message": "not found"})
            with self.admin() as c:
                rows = c.execute("select attname, format_type(atttypid, atttypmod) from pg_attribute where attrelid = to_regclass(%s) and attnum > 0 and not attisdropped",
                                 (f"public.{table}",)).fetchall()
            if not rows:
                raise Rejected(404, {"code": "42P01", "message": f"relation public.{table} does not exist"})
            self._types[table] = {str(n): str(t) for n, t in rows}
        return self._types[table]

    def primary_key(self, table: str) -> list[str]:
        if table not in self._pk:
            with self.admin() as c:
                rows = c.execute("select a.attname from pg_index i join pg_attribute a on a.attrelid = i.indrelid and a.attnum = any(i.indkey) where i.indrelid = to_regclass(%s) and i.indisprimary",
                                 (f"public.{table}",)).fetchall()
            self._pk[table] = [str(r[0]) for r in rows]
        return self._pk[table]

    def run(self, claims: dict[str, Any], work: Any) -> Any:
        """Run `work(cursor)` inside one transaction as the caller's database role, so row-level security decides."""
        role = claims.get("role", "anon")
        if role not in ("anon", "authenticated", "service_role"):
            role = "anon"
        with psycopg.connect(self.uri) as conn:
            cur = conn.cursor()
            cur.execute("select set_config('request.jwt.claims', %s, true)", (json.dumps(claims),))
            cur.execute(sql.SQL("set local role {}").format(sql.Identifier(role)))
            try:
                return work(cur)
            except psycopg.Error as err:
                conn.rollback()
                code = err.sqlstate or ""
                status = {"42501": 403, "23505": 409, "23503": 409, "42P01": 404}.get(code, 400)
                if code == "42501" and role == "anon":
                    status = 401
                raise Rejected(status, {"code": code, "message": str(err).splitlines()[0], "details": None, "hint": None}) from None


def _filters(table: str, table_cols: dict[str, str], query: list[tuple[str, str]]) -> tuple[sql.Composable, list[Any]]:
    parts: list[sql.Composable] = []
    params: list[Any] = []
    for key, raw in query:
        if key in RESERVED:
            continue
        if key not in table_cols:
            raise Rejected(400, {"message": f"unknown column {key}"})
        neg = raw.startswith("not.")
        op, _, value = (raw[4:] if neg else raw).partition(".")
        col = sql.Identifier(table, key)  # qualified: an update joins a second row source with the same column names
        if op == "is":
            frag: sql.Composable = sql.SQL("{} is null").format(col) if value == "null" else sql.SQL("{} is {}").format(col, sql.SQL(value))
        elif op == "in":
            items = [v.strip().strip('"') for v in value.strip("()").split(",") if v.strip()]
            frag = sql.SQL("{} = any(%s::{}[])").format(col, sql.SQL(table_cols[key]))
            params.append(items)
        else:
            symbol = {"eq": "=", "neq": "<>", "gt": ">", "gte": ">=", "lt": "<", "lte": "<=", "like": "like", "ilike": "ilike"}.get(op)
            if symbol is None:
                raise Rejected(400, {"message": f"unsupported filter {op}"})
            frag = sql.SQL("{} {} %s::{}").format(col, sql.SQL(symbol), sql.SQL(table_cols[key]))
            params.append(value)
        parts.append(sql.SQL("not ({})").format(frag) if neg else frag)
    return (sql.SQL(" and ").join(parts) if parts else sql.SQL("true")), params


def _select_list(cols: dict[str, str], select: str) -> sql.Composable:
    if select in ("", "*"):
        return sql.SQL("*")
    names = [s.strip() for s in select.split(",") if s.strip()]
    for n in names:
        if n not in cols:
            raise Rejected(400, {"message": f"unknown column {n}"})
    return sql.SQL(", ").join(sql.Identifier(n) for n in names)


def _order(cols: dict[str, str], value: str) -> sql.Composable:
    out = []
    for item in [i for i in value.split(",") if i]:
        name, _, direction = item.partition(".")
        if name not in cols:
            raise Rejected(400, {"message": f"unknown column {name}"})
        out.append(sql.SQL("{} {}").format(sql.Identifier(name), sql.SQL("desc" if direction.startswith("desc") else "asc")))
    return sql.SQL(" order by ") + sql.SQL(", ").join(out) if out else sql.SQL("")


def rest(db: Database, method: str, table: str, query: list[tuple[str, str]], body: Any, headers: dict[str, str], claims: dict[str, Any]) -> tuple[int, Any]:
    q = dict(query)
    prefer = headers.get("prefer", "")
    wants_rows = "return=representation" in prefer
    single = "vnd.pgrst.object" in headers.get("accept", "")
    cols = db.columns(table)
    where, params = _filters(table, cols, query)
    tbl = sql.Identifier(table)

    def work(cur: psycopg.Cursor[Any]) -> tuple[int, Any]:
        if method == "GET":
            stmt = sql.SQL("select coalesce(json_agg(t), '[]'::json) from (select {} from {} where {}{}{}{}) t").format(
                _select_list(cols, q.get("select", "*")), tbl, where, _order(cols, q.get("order", "")),
                sql.SQL(f" limit {int(q['limit'])}") if "limit" in q else sql.SQL(""), sql.SQL(f" offset {int(q['offset'])}") if "offset" in q else sql.SQL(""))
            rows = cur.execute(stmt, params).fetchone()[0]  # type: ignore[index]
            return 200, rows
        if method in ("POST", "PATCH"):
            if not isinstance(body, (dict, list)):
                raise Rejected(400, {"message": "JSON body required"})
            records = body if isinstance(body, list) else [body]
            keys = [k for k in dict.fromkeys(k for r in records for k in r)]
            for k in keys:
                if k not in cols:
                    raise Rejected(400, {"message": f"unknown column {k}", "code": "PGRST204"})
            returning = sql.SQL(" returning {}.*").format(tbl) if wants_rows else sql.SQL("")  # the table's own columns only (an update also joins the new values)
            data = json.dumps(records)
            if method == "POST" and keys:
                names = sql.SQL(", ").join(sql.Identifier(k) for k in keys)
                source = sql.SQL("select {} from json_populate_recordset(null::{}, %s::json)").format(names, tbl)
                conflict: sql.Composable = sql.SQL("")
                if "resolution=" in prefer:
                    target = [c for c in q.get("on_conflict", "").split(",") if c] or db.primary_key(table)
                    sets = [k for k in keys if k not in target]
                    conflict = sql.SQL(" on conflict ({}) do ").format(sql.SQL(", ").join(sql.Identifier(c) for c in target)) + (
                        sql.SQL("update set ") + sql.SQL(", ").join(sql.SQL("{} = excluded.{}").format(sql.Identifier(k), sql.Identifier(k)) for k in sets)
                        if "merge-duplicates" in prefer and sets else sql.SQL("nothing"))
                stmt = sql.SQL("insert into {} ({}) {}{}{}").format(tbl, names, source, conflict, returning)
                cur.execute(stmt, [data])
                status = 201
            elif method == "POST":
                raise Rejected(400, {"message": "empty body"})
            else:
                assignments = sql.SQL(", ").join(sql.SQL("{} = r.{}").format(sql.Identifier(k), sql.Identifier(k)) for k in keys)
                stmt = sql.SQL("update {} set {} from json_populate_record(null::{}, %s::json) r where {}{}").format(tbl, assignments, tbl, where, returning)
                cur.execute(stmt, [json.dumps(records[0]), *params])
                status = 200 if wants_rows else 204
            if wants_rows:
                got = [dict(zip([d.name for d in cur.description or []], row, strict=True)) for row in cur.fetchall()]
                return status, got
            return status, None
        raise Rejected(405, {"message": "method not allowed"})

    status, out = db.run(claims, work)
    if single and isinstance(out, list):
        if len(out) != 1:
            raise Rejected(406, {"code": "PGRST116", "message": "JSON object requested, multiple (or no) rows returned", "details": f"The result contains {len(out)} rows", "hint": None})
        out = out[0]
    return status, json.loads(json.dumps(out, default=str))


def rpc(db: Database, name: str, body: dict[str, Any], claims: dict[str, Any]) -> Any:
    if not NAME.match(name):
        raise Rejected(404, {"message": "not found"})
    with db.admin() as c:
        args = c.execute("select unnest(proargnames), unnest(proargtypes::regtype[]::text[]) from pg_proc where proname = %s and pronamespace = 'public'::regnamespace", (name,)).fetchall()
    if not args and name not in {"is_intake_staff"}:
        pass
    call = sql.SQL("select to_json({}({}))").format(
        sql.Identifier(name), sql.SQL(", ").join(sql.SQL("{} => %s::{}").format(sql.Identifier(str(n)), sql.SQL(str(t))) for n, t in args if n in body))
    values = [body[str(n)] for n, _ in args if n in body]
    return db.run(claims, lambda cur: cur.execute(call, values).fetchone()[0])


def _multipart(body: bytes, content_type: str) -> bytes:
    boundary = content_type.split("boundary=")[1].strip().strip('"').encode()
    for part in body.split(b"--" + boundary):
        head, sep, data = part.partition(b"\r\n\r\n")
        if sep and b"filename=" in head or (sep and b'name=""' in head) or (sep and b'name="file"' in head):
            return data[:-2] if data.endswith(b"\r\n") else data
    raise Rejected(400, {"message": "no file in the upload"})


def make_server(port: int, db: Database, accounts: Accounts, files: Path) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, payload: Any = None, raw: bytes | None = None, ctype: str = "application/json") -> None:
            data = raw if raw is not None else (b"" if payload is None else json.dumps(payload).encode())
            self.send_response(status)
            self.send_header("access-control-allow-origin", "*")
            self.send_header("access-control-allow-headers", self.headers.get("access-control-request-headers", "*"))
            self.send_header("access-control-allow-methods", "GET, POST, PATCH, PUT, DELETE, OPTIONS")
            self.send_header("access-control-expose-headers", "content-range")
            if data:
                self.send_header("content-type", ctype)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _claims(self) -> dict[str, Any]:
            token = (self.headers.get("authorization") or "").removeprefix("Bearer ").strip() or self.headers.get("apikey", "")
            return read_jwt(token) or {"role": "anon"}

        def _handle(self, method: str) -> None:
            url = urlparse(self.path)
            query = parse_qsl(url.query, keep_blank_values=True)
            raw = self.rfile.read(int(self.headers.get("content-length") or 0)) if method in ("POST", "PATCH", "PUT") else b""
            headers = {k.lower(): v for k, v in self.headers.items()}
            try:
                if method == "OPTIONS":
                    return self._send(204)
                path = url.path
                if path.startswith("/auth/v1/"):
                    return self._auth(method, path.removeprefix("/auth/v1/"), dict(query), raw)
                if path.startswith("/rest/v1/"):
                    name = path.removeprefix("/rest/v1/")
                    body = json.loads(raw) if raw else None
                    if name.startswith("rpc/"):
                        return self._send(200, rpc(db, name[4:], body or {}, self._claims()))
                    status, out = rest(db, method, name, query, body, headers, self._claims())
                    return self._send(status, out)
                if path.startswith("/storage/v1/object/"):
                    return self._storage(method, unquote(path.removeprefix("/storage/v1/object/")), raw, headers)
                self._send(404, {"message": "not found"})
            except Rejected as err:
                self._send(err.status, err.body)
            except Exception as err:
                print(f"local supabase: {type(err).__name__}")
                self._send(500, {"message": "internal error"})

        def _auth(self, method: str, name: str, query: dict[str, str], raw: bytes) -> None:
            body = json.loads(raw) if raw else {}
            if name == "signup":
                user = accounts.add(str(body.get("email", "")), str(body.get("password", "")))
                return self._send(200, accounts.session(user))
            if name == "token":
                if query.get("grant_type") == "refresh_token":
                    return self._send(200, accounts.session(accounts.by_refresh(str(body.get("refresh_token", "")))))
                found = accounts.users.get(str(body.get("email", "")).strip().lower())
                if not found or not hmac.compare_digest(found["password"], str(body.get("password", ""))):
                    raise Rejected(400, {"error": "invalid_grant", "error_description": "Invalid login credentials", "code": 400, "error_code": "invalid_credentials", "msg": "Invalid login credentials"})
                return self._send(200, accounts.session(found))
            if name == "user":
                claims = read_jwt((self.headers.get("authorization") or "").removeprefix("Bearer ").strip())
                if not claims or "sub" not in claims:
                    raise Rejected(401, {"msg": "invalid JWT"})
                return self._send(200, {"id": claims["sub"], "email": claims["email"], "aud": "authenticated", "role": "authenticated"})
            if name == "logout":
                return self._send(204)
            raise Rejected(404, {"message": "not found"})

        def _storage(self, method: str, rest_path: str, raw: bytes, headers: dict[str, str]) -> None:
            claims = self._claims()
            if method == "GET":
                bucket, _, name = rest_path.removeprefix("authenticated/").partition("/")
                found = db.run(claims, lambda cur: cur.execute("select 1 from storage.objects where bucket_id = %s and name = %s", (bucket, name)).fetchone())
                disk = files / bucket / name
                if not found or not disk.exists():
                    raise Rejected(404, {"statusCode": "404", "error": "not_found", "message": "Object not found"})
                return self._send(200, raw=disk.read_bytes(), ctype="application/octet-stream")
            if method != "POST":
                raise Rejected(405, {"message": "method not allowed"})
            bucket, _, name = rest_path.partition("/")
            data = _multipart(raw, headers["content-type"]) if headers.get("content-type", "").startswith("multipart/") else raw
            with db.admin() as c:
                exists = c.execute("select 1 from storage.objects where bucket_id = %s and name = %s", (bucket, name)).fetchone()
            if exists and headers.get("x-upsert", "false") != "true":
                raise Rejected(400, {"statusCode": "409", "error": "Duplicate", "message": "The resource already exists"})
            db.run(claims, lambda cur: cur.execute("insert into storage.objects (bucket_id, name) values (%s, %s)", (bucket, name)))
            (files / bucket / name).parent.mkdir(parents=True, exist_ok=True)
            (files / bucket / name).write_bytes(data)
            self._send(200, {"Key": f"{bucket}/{name}", "Id": str(uuid.uuid4())})

        def do_GET(self) -> None: self._handle("GET")
        def do_POST(self) -> None: self._handle("POST")
        def do_PATCH(self) -> None: self._handle("PATCH")
        def do_PUT(self) -> None: self._handle("PUT")
        def do_DELETE(self) -> None: self._handle("DELETE")
        def do_OPTIONS(self) -> None: self._handle("OPTIONS")

        def log_message(self, format: str, *args: object) -> None:
            return

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
