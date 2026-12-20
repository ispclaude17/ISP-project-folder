-- Every application must carry a contact email. Run after 01 to 05.
-- Older rows keep an empty address; the check below applies to every new or changed row (NOT VALID), and there is no default.
alter table intake_cases add column if not exists contact_email text not null default '';
alter table intake_cases alter column contact_email drop default;
alter table intake_cases drop constraint if exists intake_cases_contact_email_format;
alter table intake_cases add constraint intake_cases_contact_email_format
  check (contact_email ~* '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$') not valid;
alter table verification_runs add column if not exists contact_email text not null default '';   -- copied at hand-over, for operators
