-- OPTIONAL hardening. Run this AFTER supabase-setup.sql, once your staff emails are filled in below.
-- UNTESTED against a live project: try it on your project and tell me if anything breaks.
--
-- Why: a list inside the website only stops people using the website. Anyone with your public key could
-- still read the table directly. This makes the database itself enforce who can see what:
--   * customers can create and read only their own applications
--   * only staff (the emails below) can read every application and record decisions

create table if not exists staff_emails (email text primary key);
insert into staff_emails (email) values
  ('analyst1@yourbank.com'),   -- replace with your real staff emails before running
  ('analyst2@yourbank.com')
on conflict do nothing;
alter table staff_emails enable row level security;  -- no policies: not readable from the website

create or replace function is_staff() returns boolean
language sql security definer set search_path = public as $$
  select exists (select 1 from staff_emails where lower(email) = lower(auth.jwt() ->> 'email'))
$$;
grant execute on function is_staff() to authenticated;

drop policy if exists "prototype read" on submissions;
drop policy if exists "prototype insert" on submissions;
drop policy if exists "prototype update" on submissions;

create policy "staff read all"       on submissions for select to authenticated using (is_staff());
create policy "customer read own"    on submissions for select to authenticated using (data ->> 'email' = auth.jwt() ->> 'email');
create policy "customer insert own"  on submissions for insert to authenticated with check (data ->> 'email' = auth.jwt() ->> 'email');
create policy "staff update"         on submissions for update to authenticated using (is_staff()) with check (is_staff());

revoke all on submissions from anon;
