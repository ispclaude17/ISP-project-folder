-- Governed learning: rules, rule set versions, and the columns that tie a result to the version used.
-- Run after 01, 02 and 03. Staff can read; only the service (the Python API) writes. Made-up data only (ADR 0003).

alter table intake_staff add column if not exists role text not null default 'analyst' check (role in ('analyst', 'viewer'));

create or replace function is_intake_analyst() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from intake_staff where user_id = auth.uid() and role = 'analyst')
$$;
grant execute on function is_intake_analyst() to authenticated;

create table if not exists verification_rules (
  id              text primary key,                                   -- 'R-1'
  type            text not null check (type in ('abbreviation', 'spacing', 'word_order', 'spelling_variant')),
  find_text       text not null,
  replace_text    text not null,
  field_kind      text not null check (field_kind in ('name', 'address', 'either')),
  business_type   text,
  status          text not null check (status in ('pending', 'approved', 'off', 'rejected')),
  approver        text not null default '',
  approver_ids    text[] not null default '{}',
  approver_names  text[] not null default '{}',
  source_analysts text[] not null default '{}',                       -- analysts whose cases produced the suggestion
  cases           int  not null default 0,
  reason          text not null default '',
  created_at      timestamptz not null default now()
);

-- One row per approval, edit or switch-off. Never changed afterwards: a result keeps pointing at the version it used.
create table if not exists verification_rule_versions (
  number  int primary key,
  action  text not null check (action in ('approve', 'edit', 'switch_off')),
  rule_id text not null,
  who     text not null,
  at      timestamptz not null default now(),
  why     text not null check (length(trim(why)) > 0),
  rules   jsonb not null                                              -- the approved and switched-off rules as they stood
);

alter table verification_runs add column if not exists rule_set_version int not null default 0;
alter table verification_runs add column if not exists planted boolean not null default false;       -- made-up test cases only
alter table verification_runs add column if not exists declared_people jsonb not null default '[]';
alter table verification_runs add column if not exists handled_by text[] not null default '{}';
alter table verification_checks add column if not exists applied_rules jsonb not null default '[]';

create or replace function verification_forbid_change() returns trigger language plpgsql as $$
begin raise exception 'verification history is never changed or deleted: %', tg_table_name; end $$;

drop trigger if exists versions_are_final on verification_rule_versions;
create trigger versions_are_final before update or delete on verification_rule_versions
  for each row execute function verification_forbid_change();
drop trigger if exists runs_are_final on verification_runs;
create trigger runs_are_final before update on verification_runs for each row execute function verification_forbid_change();
drop trigger if exists checks_are_final on verification_checks;
create trigger checks_are_final before update on verification_checks for each row execute function verification_forbid_change();

alter table verification_rules enable row level security;
alter table verification_rule_versions enable row level security;
revoke all on verification_rules, verification_rule_versions from anon, authenticated;
grant select on verification_rules, verification_rule_versions to authenticated;
create policy "staff read rules" on verification_rules for select to authenticated using (is_intake_staff());
create policy "staff read rule versions" on verification_rule_versions for select to authenticated using (is_intake_staff());
