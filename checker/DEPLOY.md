# Putting Intake online (steps only the owner can do)

Nothing below has been done. It needs your logins and keys, which are never written to files or chat.

1. **Supabase**: SQL Editor, paste and Run, in order: `checker/supabase/01-intake-schema.sql`, `02-verification-schema.sql`, `03-seed-registry.sql` (made-up registry records). Then Authentication, Providers: email on. (To let a teammate act as operator: `insert into intake_staff values ('<their user id>');`.)
2. **Vercel project settings, environment variables** (Settings, Environment Variables):
   `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` (secret, server only), `ANTHROPIC_API_KEY` or `GEMINI_API_KEY` (secret, optional; Claude is used when both are set; `GEMINI_API_KEY_2` and `GEMINI_API_KEY_3` are optional spares, used when the first is used up or refused; without either the backend uses a built-in reader that only understands the made-up demo documents in `checker/demo/documents`, the rules screen proposes plain suggestions, there is no model flag, and every Letter uses the fixed template).
   Optional: `VERIFICATION_NAME_VERIFIED`, `VERIFICATION_NAME_REVIEW`, `VERIFICATION_ADDRESS_VERIFIED`, `VERIFICATION_ADDRESS_REVIEW` (matching bands), `VERIFICATION_MODEL` (default `claude-haiku-5-5`, or `gemini-3.5-flash-lite` with a Gemini key), `VERIFICATION_DAILY_CALL_CAP` (default 300, its own counter), `VERIFICATION_DEMO_DOWN_SOURCE` (demo only: comma-separated sources such as `pan` that act as unreachable), `VERIFICATION_CLOSENESS_FLOOR` (default 0.92) and `VERIFICATION_ADDRESS_CLOSENESS_FLOOR` (default 0.85): a low-risk name or address difference at or above its floor is approved by the agent, below it the agent asks for documents, `VERIFICATION_SUGGESTION_DAILY_CAP` (default 100, rule-suggestion model calls), `INTAKE_MODEL` (default `claude-haiku-5-5`, or `gemini-3.5-flash-lite` with a Gemini key), `INTAKE_DAILY_CALL_CAP` (default 500), `INTAKE_UPLOADS_PER_HOUR` (default 30).
3. **Functions**: deploy `checker/` as a Vercel project (`api/*.py` are the functions; `pyproject.toml` lists what gets installed, including the OCR packages). ADR 0004 says what to do if the 500 MB size limit is exceeded (move the agent to a container host).
4. **Website**: `onboarding-web/customer-site` already has the page at `#/intake`. Set `VITE_INTAKE_API_URL` to the functions' address if they are not on the same domain (then also set `INTAKE_ALLOWED_ORIGIN` to the site's address so browsers may call the functions).
5. **Live accuracy run**: in a terminal, `export ANTHROPIC_API_KEY=...` (not in chat), then from `checker/`: `.venv/bin/python -m scripts.live_check`.


## Governed learning (ticket 03)
1. Run `supabase/04-rules-schema.sql` after 01, 02 and 03. It adds a `role` column to `intake_staff` (default `analyst`; use `viewer` for staff who may read but not change rules), the rules and rule set version tables, and blocks any change to stored runs, checks and versions.
2. The Rules tab in the operator Workspace calls `/api/rules?action=...`. Set `VITE_VERIFICATION_API_URL` in the operator site the same way as the customer site's `VITE_INTAKE_API_URL`. The function reads the caller's role from the staff table, never from the browser.
3. The approved rule set is read at each hand-over, so approving or switching off a rule affects only Runs started afterwards.


## Tiers and decisions (ADR 0009)
1. Run `supabase/05-decisions-schema.sql` after 01 to 04. It adds the tier columns and the decisions table (append-only, staff and the case's owner can read, only the service writes).
2. Deploy `api/decide.py` with the others. The operator site calls it (`VITE_VERIFICATION_API_URL`) when an operator approves, requests documents or rejects.
3. The agent approves verified Runs and decides low-risk ones at hand-over; medium and high risk wait for an operator in the Workspace.


## Contact email and Letters (ADR 0010)
1. Run `supabase/06-contact-email.sql` and `07-letters.sql` after 01 to 05. 06 makes a contact email compulsory on every application; 07 adds the Outbox (the `letters` table: one Letter per Decision, wording fixed once written).
2. Optional settings: `LETTER_FROM_NAME`, `LETTER_FROM_ADDRESS`, `APPLICANT_SITE_URL` (the address the "more documents" email links to), `LETTER_FOOTER`.
3. Letters are only recorded in the Outbox until you set `LETTER_SMTP_HOST`. Then every new Letter is sent over plain SMTP using `LETTER_SMTP_PORT` (default 587), `LETTER_SMTP_USER`, `LETTER_SMTP_PASSWORD` and `LETTER_SMTP_SECURITY` (`starttls` by default, or `ssl`, or `none`). Keep the password in the host's settings only, never in a file.
   Optional: the model that words each Letter (ANTHROPIC_API_KEY or GEMINI_API_KEY is needed, and it is the only thing the model does) is `LETTER_MODEL` (default `claude-haiku-5-5`, or `gemini-3.5-flash-lite` with a Gemini key) with its own daily cap `LETTER_DAILY_CALL_CAP` (default 300). Without a key every Letter uses the fixed template, and the Workspace shows which was used.
4. Deploy `api/letters.py` too. Operators use it for "Send again" and "Send any waiting emails". Run `supabase/07-letters.sql` again on a project that already has it only after dropping the old `letters` table: this version adds the `sending` state and the claim columns.
