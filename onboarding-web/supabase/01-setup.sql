-- Run once in Supabase: SQL Editor -> New query -> paste -> Run.
-- Shared table so the customer site and the operator site see the same applications.
create table if not exists submissions (
  id text primary key,
  data jsonb not null,
  updated_at timestamptz default now()
);

alter table submissions enable row level security;

-- Prototype only: anyone with the site can read and write. Fine for synthetic data.
-- Tighten these before any real use.
create policy "prototype read"   on submissions for select using (true);
create policy "prototype insert" on submissions for insert with check (true);
create policy "prototype update" on submissions for update using (true);

-- Newer Supabase projects do not grant table access automatically. Without this you get
-- "permission denied for table submissions".
grant usage on schema public to anon, authenticated;
grant select, insert, update on public.submissions to anon, authenticated;
