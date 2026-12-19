# Putting Intake online (steps only the owner can do)

Nothing below has been done. It needs your logins and keys, which are never written to files or chat.

1. **Supabase**: SQL Editor, paste and Run, in order: `checker/supabase/01-intake-schema.sql`, `02-verification-schema.sql`, `03-seed-registry.sql` (made-up registry records). Then Authentication, Providers: email on. (To let a teammate act as operator: `insert into intake_staff values ('<their user id>');`.)
2. **Vercel project settings, environment variables** (Settings, Environment Variables):
   `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` (secret, server only), `ANTHROPIC_API_KEY` (secret).
   Optional: `VERIFICATION_NAME_VERIFIED`, `VERIFICATION_NAME_REVIEW`, `VERIFICATION_ADDRESS_VERIFIED`, `VERIFICATION_ADDRESS_REVIEW` (matching bands), `VERIFICATION_MODEL` (default `claude-haiku-5-5`), `VERIFICATION_DAILY_CALL_CAP` (default 300, its own counter), `VERIFICATION_DEMO_DOWN_SOURCE` (demo only: comma-separated sources such as `pan` that act as unreachable), `VERIFICATION_SUGGESTION_DAILY_CAP` (default 100, rule-suggestion model calls), `INTAKE_MODEL` (default `claude-haiku-5-5`), `INTAKE_DAILY_CALL_CAP` (default 500), `INTAKE_UPLOADS_PER_HOUR` (default 30).
3. **Functions**: deploy `checker/` as a Vercel project (`api/*.py` are the functions; `requirements.txt` lists what gets installed, including the OCR packages). ADR 0004 says what to do if the 500 MB size limit is exceeded (move the agent to a container host).
4. **Website**: `onboarding-web/customer-site` already has the page at `#/intake`. Set `VITE_INTAKE_API_URL` to the functions' address if they are not on the same domain (then also set `INTAKE_ALLOWED_ORIGIN` to the site's address so browsers may call the functions).
5. **Live accuracy run**: in a terminal, `export ANTHROPIC_API_KEY=...` (not in chat), then from `checker/`: `.venv/bin/python -m scripts.live_check`.


## Governed learning (ticket 03)
1. Run `supabase/04-rules-schema.sql` after 01, 02 and 03. It adds a `role` column to `intake_staff` (default `analyst`; use `viewer` for staff who may read but not change rules), the rules and rule set version tables, and blocks any change to stored runs, checks and versions.
2. The Rules tab in the operator Workspace calls `/api/rules?action=...`. Set `VITE_VERIFICATION_API_URL` in the operator site the same way as the customer site's `VITE_INTAKE_API_URL`. The function reads the caller's role from the staff table, never from the browser.
3. The approved rule set is read at each hand-over, so approving or switching off a rule affects only Runs started afterwards.
