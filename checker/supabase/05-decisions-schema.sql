-- Tiers and decisions (ADR 0009). Run after 01 to 04. Staff read every decision; an applicant reads only their own case's.
-- Only the service (the Python API) writes. A decision is never changed or deleted: a new one is added instead.

alter table verification_runs add column if not exists tier text not null default 'medium' check (tier in ('verified', 'low', 'medium', 'high'));
alter table verification_runs add column if not exists tier_reasons jsonb not null default '[]';   -- check ids only, never values

create table if not exists verification_decisions (
  id         uuid primary key default gen_random_uuid(),
  case_id    uuid not null references intake_cases (id),
  run        int  not null,
  decision   text not null check (decision in ('approve', 'more', 'reject')),
  decided_by text not null,                                   -- 'Agent' or an operator's name
  auto       boolean not null,
  tier       text not null,
  reason     text not null check (length(trim(reason)) > 0),
  created_at timestamptz not null default clock_timestamp()
);
create index if not exists verification_decisions_case on verification_decisions (case_id, created_at);
-- One automatic and one operator Decision per Run, so two people (or the agent and a person) cannot both decide it at once.
create unique index if not exists verification_decisions_one_automatic on verification_decisions (case_id, run) where auto;
create unique index if not exists verification_decisions_one_operator on verification_decisions (case_id, run) where not auto;

drop trigger if exists decisions_are_final on verification_decisions;
create trigger decisions_are_final before update or delete on verification_decisions
  for each row execute function verification_forbid_change();

alter table verification_decisions enable row level security;
revoke all on verification_decisions from anon, authenticated;
grant select on verification_decisions to authenticated;
create policy "staff read decisions" on verification_decisions for select to authenticated using (is_intake_staff());
create policy "applicant reads own decisions" on verification_decisions for select to authenticated using (owns_intake_case(case_id));
