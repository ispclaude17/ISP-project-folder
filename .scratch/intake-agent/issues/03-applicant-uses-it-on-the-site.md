# 03: The applicant uses it on the site (real model, Supabase, upload page, live check)

Spec: `.scratch/intake-agent/spec.md`. Decisions: ADR 0002, 0003, 0004. Terms as in `CONTEXT.md`.

**What to build:** An applicant signs in, declares their business type, business name and people, uploads their pack one document per slot on the website, and sees errors, the missing list and flags as they go. On submit, Verification receives one application record. Adds the real model client behind the existing interface (key in an environment variable only, model name a setting, daily call cap); private storage with one folder per case and short-lived signed links; row-level security so an applicant reads only their own cases, files and records; a staff-roles table for operators; the "made-up data only" banner. Ends with one live run against the real model API on generated documents that reports field accuracy honestly, kept apart from the automatic tests.

**Blocked by:** 02 (Read one file).

**Status:** built and tested locally; deploy + live model run waiting on owner (see checker/DEPLOY.md)

- [ ] Sign-in, start-of-case form and per-slot upload page work end to end on the deployed site
- [x] Applicant sees file errors with their reason codes, the missing list and flags in plain language, and never scores or tiers
- [x] Database test: one applicant cannot read another's rows or files
- [x] Limits enforced: 10 uploads per case per hour (now a setting, default 30: a two-partner partnership needs 11 uploads before any retry), daily model-call cap, sign-in required
- [x] Submitting a complete pack hands one application record to Verification (a stub receiver is fine until Verification exists)
- [x] The "made-up data only, do not upload real documents" banner is visible at the upload step
- [ ] Live run on generated documents reports field accuracy; no target set in advance, key never written to a file or log
- [ ] Planning documents' superseded notes still point at the spec

## Comments

- Done and tested: Supabase schema + RLS on real Postgres (stand-in for Supabase auth/storage, so not a live-project test), service/router with fake store, Supabase store on a mock HTTP transport (key separation checked), 100 tests, mypy strict clean, mutation checks on RLS/limit/key/sign-in all failed as intended. Customer-site page `#/intake` typechecks and builds; **not clicked through against a live Supabase project**.
- Not done (needs the owner): "works end to end on the deployed site", live model accuracy run (`python -m scripts.live_check`; harness verified with the stand-in only), Vercel deploy. "Superseded notes" were not re-checked this ticket.
- The hourly cap differs from the grilled "10": flagged for the owner to confirm.
