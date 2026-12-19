# 0008. Verification starts automatically, in the same Python service

Status: accepted, 2026-12-19.

## Context
Intake hands over an application record on Submit. Verification could be triggered by an operator, or run as a separate queued job.

## Decision
Verification starts automatically when Intake hands the record over and runs in the same Python service on Vercel. Results go to new Supabase tables with a citation per check. The pretend registry is also in Supabase, behind a `Registry` interface, readable by the service only. Applicants never see Verification results; operators see them through staff-only row-level security.

## Consequences
Registry look-ups with two retries must fit one function call. If a run is too slow, the fallback is a queued job (the code path stays the same, only the trigger moves). A demo-only setting makes one source fail so `source_unavailable` can be shown.
