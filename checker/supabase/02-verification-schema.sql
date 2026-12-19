-- Verification: the pretend registry, and the results of each Run. Run after 01-intake-schema.sql.
-- Made-up data only (ADR 0003). Applicants never see any of this; staff read results; only the service writes.

create table if not exists registry_pan   (key text primary key, record_id text not null, name text not null);
create table if not exists registry_gstin (key text primary key, record_id text not null, name text not null, address text);
alter table registry_pan enable row level security;     -- no policies and no grants: the service key only
alter table registry_gstin enable row level security;

create table if not exists verification_runs (
  id          uuid primary key default gen_random_uuid(),
  case_id     uuid not null references intake_cases(id) on delete cascade,
  run         int  not null,
  attempt     int  not null default 1,             -- a manual re-check is a new attempt beside the old one
  as_of       date not null,
  business_name text not null,                     -- a snapshot, so staff need no access to the applicant's case
  business_type text not null,
  model_step  text not null default 'not_run',
  created_at  timestamptz not null default now(),
  unique (case_id, run, attempt)
);

create table if not exists verification_checks (
  id          uuid primary key default gen_random_uuid(),
  run_id      uuid not null references verification_runs(id) on delete cascade,
  position    int  not null,
  check_id    text not null,
  group_name  text not null,
  label       text not null,
  tag         text not null check (tag in ('RBI', 'bank')),
  status      text not null check (status in ('verified','mismatch','invalid','expired','needs_review','source_unavailable','not_checked')),
  why         text not null,
  values      jsonb not null default '{}',
  similarity  numeric,
  citations   jsonb not null default '[]',
  partly      text
);
create index if not exists verification_checks_run on verification_checks (run_id, position);

alter table verification_runs   enable row level security;
alter table verification_checks enable row level security;

create policy "staff: read runs"   on verification_runs   for select to authenticated using (is_intake_staff());
create policy "staff: read checks" on verification_checks for select to authenticated using (is_intake_staff());

revoke all on registry_pan, registry_gstin, verification_runs, verification_checks from anon, authenticated;
grant select on verification_runs, verification_checks to authenticated;
