-- The backend talks to the database as the service role. In this project the service role had no
-- table privileges, so every backend call was refused (403). Give it what it needs on the app tables.
grant select, insert, update, delete on
  public.intake_cases, public.intake_model_calls, public.intake_records, public.intake_staff, public.intake_uploads,
  public.letter_model_calls, public.letters,
  public.registry_gstin, public.registry_pan, public.registry_registration,
  public.verification_checks, public.verification_decisions, public.verification_model_calls,
  public.verification_rule_versions, public.verification_rules, public.verification_runs
to service_role;
