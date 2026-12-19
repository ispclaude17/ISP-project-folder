-- Intake: tables, row-level security and the private file bucket. Run once in Supabase: SQL Editor -> New query -> paste -> Run.
-- New tables only (prefix intake_). It does not touch the prototype's `submissions` table.
-- Made-up data only (ADR 0003). Applicants reach only their own cases and files. The agent service writes readings and
-- records with the service-role key, which bypasses these rules and must never reach the browser.

create table if not exists intake_staff (user_id uuid primary key);   -- operators; no policies, so not readable from the site
alter table intake_staff enable row level security;

create table if not exists intake_cases (
  id            uuid primary key default gen_random_uuid(),
  owner         uuid not null default auth.uid(),
  business_type text not null check (business_type in ('proprietorship','partnership','llp','private_limited','opc')),
  business_name text not null,
  people        jsonb not null default '[]',
  not_applicable jsonb not null default '[]',
  run           int  not null default 1,
  created_at    timestamptz not null default now()
);

create table if not exists intake_uploads (   -- one row per file the agent has seen; written by the service only
  id         uuid primary key default gen_random_uuid(),
  case_id    uuid not null references intake_cases(id) on delete cascade,
  slot       text not null,
  file_path  text not null,
  file_hash  text,
  status     text not null,                  -- added | replaced | already_uploaded | error
  error_code text,
  reading    jsonb,
  created_at timestamptz not null default now()
);
create index if not exists intake_uploads_case on intake_uploads (case_id, created_at);

create table if not exists intake_records (   -- the application record handed to Verification, one per submitted run
  id             uuid primary key default gen_random_uuid(),
  case_id        uuid not null references intake_cases(id) on delete cascade,
  run            int  not null,
  record         jsonb not null,
  handed_over_at timestamptz,
  unique (case_id, run)
);

create table if not exists intake_model_calls (day date primary key, calls int not null default 0);  -- the daily cap
alter table intake_model_calls enable row level security;

create or replace function is_intake_staff() returns boolean
language sql security definer stable set search_path = public as $$
  select exists (select 1 from intake_staff where user_id = auth.uid())
$$;
create or replace function owns_intake_case(case_uuid uuid) returns boolean
language sql security definer stable set search_path = public as $$
  select exists (select 1 from intake_cases where id = case_uuid and owner = auth.uid())
$$;

alter table intake_cases   enable row level security;
alter table intake_uploads enable row level security;
alter table intake_records enable row level security;

create policy "own cases: read"   on intake_cases for select to authenticated using (owner = auth.uid());
create policy "own cases: create" on intake_cases for insert to authenticated with check (owner = auth.uid());
create policy "own cases: edit"   on intake_cases for update to authenticated using (owner = auth.uid()) with check (owner = auth.uid());
create policy "own uploads: read" on intake_uploads for select to authenticated using (owns_intake_case(case_id));
create policy "own records: read" on intake_records for select to authenticated using (owns_intake_case(case_id));
-- Operators see only what was handed over to Verification, never uploads or files.
create policy "staff: handed-over records" on intake_records for select to authenticated
  using (is_intake_staff() and handed_over_at is not null);

revoke all on intake_staff, intake_cases, intake_uploads, intake_records, intake_model_calls from anon, authenticated;
grant select, insert on intake_cases to authenticated;
grant update (not_applicable) on intake_cases to authenticated;  -- nothing else may change once created
grant select on intake_uploads, intake_records to authenticated;
grant execute on function is_intake_staff(), owns_intake_case(uuid) to authenticated;

-- Private bucket, one folder per case: <case id>/<slot>/<file>. No update or delete: a replacement is a new file.
insert into storage.buckets (id, name, public) values ('intake-files', 'intake-files', false) on conflict (id) do nothing;
create policy "own case files: upload" on storage.objects for insert to authenticated
  with check (bucket_id = 'intake-files' and owns_intake_case(((storage.foldername(name))[1])::uuid));
create policy "own case files: read" on storage.objects for select to authenticated
  using (bucket_id = 'intake-files' and owns_intake_case(((storage.foldername(name))[1])::uuid));

-- The daily model-call cap: one atomic counter, callable only by the service.
create or replace function intake_take_call(d date, lim int) returns boolean
language plpgsql security definer set search_path = public as $$
declare n int;
begin
  if lim <= 0 then return false; end if;   -- a cap of 0 switches the model off
  insert into intake_model_calls (day, calls) values (d, 1)
  on conflict (day) do update set calls = intake_model_calls.calls + 1 where intake_model_calls.calls < lim
  returning calls into n;
  return n is not null;
end $$;
revoke all on function intake_take_call(date, int) from public, anon, authenticated;
grant execute on function intake_take_call(date, int) to service_role;
