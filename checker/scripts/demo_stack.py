"""Run the whole thing on this computer with no Supabase account, no keys and no internet:

    cd checker && .venv/bin/python -m scripts.demo_stack

Starts a real Postgres (pgserver) with the project's SQL, a local stand-in for the Supabase web interface (port 54321) and the
two agents' API (port 8787). Documents are read by the scripted reader the tests use, which understands our made-up layout
(see checker/demo/documents), not by a language model. Set ANTHROPIC_API_KEY to use the real reader and suggestion model instead.
Everything is wiped each time it starts. Made-up data and demo accounts only.
"""

import os
import shutil
import sys
import threading
import uuid
from pathlib import Path
from typing import Any

import httpx
import pgserver
import psycopg

from checker.intake.model import Model
from checker.intake.ocr import OcrEngine
from checker.intake.web import Deps
from checker.verification.lifecycle import Analyst, ProposalRequest, ProposedRule, RuleBook, RuleProposer
from checker.verification.decide_web import DecideDeps
from checker.verification.letters_web import LettersDeps
from checker.verification.rules_web import RulesDeps
from checker.verification.supabase_rules import SupabaseRuleRepo, analyst_for, load_stored_runs
from scripts import local_supabase as ls
from scripts.mail_sink import MailSink
from scripts.serve_local import load_env_file, make_server as make_api

ROOT = Path(__file__).resolve().parent.parent
SQL = [ROOT / "tests" / "supabase_stub.sql", ROOT.parent / "onboarding-web" / "supabase" / "01-setup.sql",
       *(ROOT / "supabase" / f for f in ("01-intake-schema.sql", "02-verification-schema.sql", "03-seed-registry.sql", "04-rules-schema.sql", "05-decisions-schema.sql", "06-contact-email.sql", "07-letters.sql"))]
URL_PORT, API_PORT = 54321, 8787
# Local demo logins. Fixed, made up, and only valid on this computer.
ACCOUNTS = {"applicant@demo.test": ("demo-pass-1", None), "analyst@demo.test": ("demo-pass-1", "analyst"),
            "analyst2@demo.test": ("demo-pass-1", "analyst"), "viewer@demo.test": ("demo-pass-1", "viewer")}


class HeuristicProposer:
    """Used when there is no model key: proposes the shorter fragment as an abbreviation of the longer. A person still decides."""

    def propose(self, request: ProposalRequest) -> ProposedRule | None:
        find, replace = sorted((request.a, request.b), key=len)
        return ProposedRule("spelling_variant" if " " in find else "abbreviation", find, replace)


def agent_deps(url: str) -> tuple[Deps, RulesDeps, DecideDeps, LettersDeps]:
    from checker.intake.supabase_store import SupabaseCounter, SupabaseRegistry, SupabaseStore, verify_user
    from checker.verification import Registry
    from checker.verification.lifecycle import RuleBook as Book

    anon, service = ls.ANON_KEY, ls.SERVICE_KEY
    http = httpx.Client(timeout=30)
    live = bool(os.environ.get("ANTHROPIC_API_KEY"))
    sys.path.insert(0, str(ROOT))
    from tests.packs import LabelledLineModel  # the scripted reader for our made-up layout

    model: Model
    ocr: OcrEngine | None = None
    proposer: RuleProposer
    flagger: Any = None
    letter_words: Any = None
    if live:
        from checker.intake.anthropic_model import AnthropicModel
        from checker.verification.anthropic_flagger import AnthropicFlagger
        from checker.verification.anthropic_proposer import AnthropicProposer

        model = AnthropicModel.from_env(counter=SupabaseCounter(url, service, client=http))
        from checker.verification.anthropic_words import AnthropicWords

        letter_words = AnthropicWords.from_env(counter=SupabaseCounter(url, service, client=http, rpc="letter_take_call"))
        flagger = AnthropicFlagger.from_env(counter=SupabaseCounter(url, service, client=http, rpc="verification_take_call"))
        proposer = AnthropicProposer.from_env(counter=SupabaseCounter(url, service, client=http, rpc="verification_take_call"))
    else:
        model, proposer = LabelledLineModel(), HeuristicProposer()
    try:
        from checker.intake.ocr import RapidOcrEngine

        ocr = RapidOcrEngine()
    except ImportError:
        pass
    registry: Registry = SupabaseRegistry(url, service, client=http)
    intake = Deps(
        verify=lambda jwt: verify_user(url, anon, jwt, client=http), store_for=lambda jwt: SupabaseStore(url, anon, service, jwt, client=http),
        model=model, ocr=ocr, registry=registry, flagger=flagger, letter_words=letter_words, rules=lambda: Book(SupabaseRuleRepo(url, service, client=http)).current(),
    )
    rules = RulesDeps(
        analyst_for=lambda token: analyst_for(url, anon, service, token, http), book=lambda: RuleBook(SupabaseRuleRepo(url, service, client=http)),
        stored_runs=lambda: load_stored_runs(url, service, http), proposer=proposer,
    )
    from checker.intake.supabase_store import SupabaseDecisions

    decide = DecideDeps(analyst_for=rules.analyst_for, store=lambda: SupabaseDecisions(url, service, http), words=lambda: letter_words)
    from checker.verification.letters import LetterSettings
    from checker.verification.mail import backend_from_env

    letters = LettersDeps(analyst_for=rules.analyst_for, store=lambda: SupabaseDecisions(url, service, http),
                          backend=lambda: backend_from_env(os.environ, LetterSettings.from_env(os.environ)))
    return intake, rules, decide, letters


def main() -> None:
    load_env_file(ROOT / ".env")  # git-ignored; may hold DEMO_STAFF_EMAILS=a@x,b@y: people to authorise as analysts in the demo
    data = ROOT / ".demo-data"
    shutil.rmtree(data, ignore_errors=True)
    (data / "files").mkdir(parents=True)
    pg = pgserver.get_server(data / "db", cleanup_mode="stop")  # type: ignore[attr-defined]
    uri = pg.get_uri()
    with psycopg.connect(uri, autocommit=True) as conn:
        for path in SQL:
            conn.execute(path.read_text())
        conn.execute("insert into registry_pan (key, record_id, name) values ('ABCPR4321K', 'pan-demo-khush', 'Khush Rajde') on conflict do nothing")  # for demo set 4 and 5
        accounts = ls.Accounts()
        for email, (password, role) in ACCOUNTS.items():
            user = accounts.add(email, password)
            if role:
                conn.execute("insert into intake_staff (user_id, role) values (%s, %s)", (user["id"], role))
        for email in [e.strip().lower() for e in os.environ.get("DEMO_STAFF_EMAILS", "").split(",") if e.strip()]:
            # They sign up themselves on the operator site; the stand-in gives each email a fixed id, so the staff row can exist already.
            conn.execute("insert into intake_staff (user_id, role) values (%s, 'analyst') on conflict do nothing", (uuid.uuid5(uuid.NAMESPACE_DNS, email),))
    url = f"http://127.0.0.1:{URL_PORT}"
    os.environ.update({"SUPABASE_URL": url, "SUPABASE_ANON_KEY": ls.ANON_KEY, "SUPABASE_SERVICE_ROLE_KEY": ls.SERVICE_KEY})
    supabase = ls.make_server(URL_PORT, ls.Database(uri), accounts, data / "files")
    # Letters are really sent, to a mail sink on this computer that keeps them as files: nothing leaves the machine.
    sink = MailSink(1025, save_to=data / "mail").start()
    os.environ.update({"LETTER_SMTP_HOST": "127.0.0.1", "LETTER_SMTP_PORT": str(sink.port), "LETTER_SMTP_SECURITY": "none"})
    intake, rules, decide, letters = agent_deps(url)
    api = make_api(API_PORT, lambda: intake, lambda: rules, lambda: decide, lambda: letters)
    for server in (supabase, api):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Local Supabase stand-in  {url}\nAgents' API              http://localhost:{API_PORT}")
    print(f"Emails: sent to a local mail sink on port {sink.port}; each one is saved as a file in {data / 'mail'} (nothing leaves this computer)")
    print("Reader:", "Anthropic model" if os.environ.get("ANTHROPIC_API_KEY") else "scripted reader for the made-up layout (no key)")
    print("\nDemo logins (this computer only), password demo-pass-1:")
    print("  customer site : applicant@demo.test   (or sign up with any email)")
    print("  operator site : analyst@demo.test, analyst2@demo.test (can act on rules), viewer@demo.test (read only)")
    print("\nNow start the sites:  npm run dev:demo  in customer-site (5173) and operator-site (5174).  Ctrl+C here to stop.")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        pg.cleanup()


if __name__ == "__main__":
    main()
