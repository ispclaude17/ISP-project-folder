-- Letters (ADR 0010): the email an applicant gets about a Decision, kept in the Outbox. Run after 01 to 06.
-- One Letter per Decision. The wording is fixed once written: only the sending state may change. Only the service writes;
-- staff read every Letter and an applicant reads their own case's.

create table if not exists letters (
  id          uuid primary key default gen_random_uuid(),
  case_id     uuid not null references intake_cases (id),
  decision_id uuid not null unique references verification_decisions (id),
  run         int  not null,
  outcome     text not null check (outcome in ('approve', 'more', 'reject')),
  to_email    text not null check (length(trim(to_email)) > 0),   -- as it was when the Decision was recorded
  subject     text not null,
  body_text   text not null,
  body_html   text not null,
  replaces    uuid references letters (id),                       -- the Letter this one replaces, when a Decision is reopened
  wording      text not null default 'template' check (wording in ('model', 'template')),   -- who worded the opening and closing
  wording_note text,                                              -- why the template was used instead of the model: a reason code only
  status      text not null default 'waiting' check (status in ('waiting', 'sending', 'recorded', 'sent', 'failed')),
  attempts    int  not null default 0,
  last_error  text,                                               -- a reason code only (an exception type), never an address or text
  claims      int  not null default 0,                            -- bumped each time someone takes the Letter to send it, so two cannot send at once
  status_at   timestamptz not null default clock_timestamp(),     -- when the state last changed
  created_at  timestamptz not null default clock_timestamp(),
  sent_at     timestamptz
);
create index if not exists letters_case on letters (case_id, created_at);

create or replace function letters_are_fixed() returns trigger language plpgsql as $$
begin
  if tg_op = 'DELETE' then raise exception 'letters are never deleted'; end if;
  if (new.case_id, new.decision_id, new.run, new.outcome, new.to_email, new.subject, new.body_text, new.body_html, new.replaces, new.created_at, new.wording, new.wording_note)
     is distinct from
     (old.case_id, old.decision_id, old.run, old.outcome, old.to_email, old.subject, old.body_text, old.body_html, old.replaces, old.created_at, old.wording, old.wording_note) then
    raise exception 'a letter''s wording is never changed';
  end if;
  return new;
end $$;
drop trigger if exists letters_are_fixed on letters;
create trigger letters_are_fixed before update or delete on letters for each row execute function letters_are_fixed();

alter table letters enable row level security;
revoke all on letters from anon, authenticated;
grant select on letters to authenticated;
create policy "staff read letters" on letters for select to authenticated using (is_intake_staff());
create policy "applicant reads own letters" on letters for select to authenticated using (owns_intake_case(case_id));

-- The Letter model's own daily cap, separate from every other agent's. One atomic counter; the service only.
create table if not exists letter_model_calls (day date primary key, calls int not null default 0);
alter table letter_model_calls enable row level security;
revoke all on letter_model_calls from anon, authenticated;
create or replace function letter_take_call(d date, lim int) returns boolean
language plpgsql security definer set search_path = public as $$
declare n int;
begin
  if lim <= 0 then return false; end if;
  insert into letter_model_calls (day, calls) values (d, 1)
  on conflict (day) do update set calls = letter_model_calls.calls + 1 where letter_model_calls.calls < lim
  returning calls into n;
  return n is not null;
end $$;
revoke all on function letter_take_call(date, int) from public, anon, authenticated;
grant execute on function letter_take_call(date, int) to service_role;
