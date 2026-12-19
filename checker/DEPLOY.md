# Putting Intake online (steps only the owner can do)

Nothing below has been done. It needs your logins and keys, which are never written to files or chat.

1. **Supabase**: SQL Editor, paste `checker/supabase/01-intake-schema.sql`, Run. Then Authentication, Providers: email on. (To let a teammate act as operator: `insert into intake_staff values ('<their user id>');`.)
2. **Vercel project settings, environment variables** (Settings, Environment Variables):
   `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` (secret, server only), `ANTHROPIC_API_KEY` (secret).
   Optional: `INTAKE_MODEL` (default `claude-haiku-5-5`), `INTAKE_DAILY_CALL_CAP` (default 500), `INTAKE_UPLOADS_PER_HOUR` (default 30).
3. **Functions**: deploy `checker/` as a Vercel project (`api/*.py` are the functions; `requirements.txt` lists what gets installed, including the OCR packages). ADR 0004 says what to do if the 500 MB size limit is exceeded (move the agent to a container host).
4. **Website**: `onboarding-web/customer-site` already has the page at `#/intake`. Set `VITE_INTAKE_API_URL` to the functions' address if they are not on the same domain (then also set `INTAKE_ALLOWED_ORIGIN` to the site's address so browsers may call the functions).
5. **Live accuracy run**: in a terminal, `export ANTHROPIC_API_KEY=...` (not in chat), then from `checker/`: `.venv/bin/python -m scripts.live_check`.
