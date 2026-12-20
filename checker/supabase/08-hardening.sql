-- Tightens function access after 01 to 07 (found by Supabase's security checker). Run after 01 to 07.
-- The helper functions are for signed-in users inside row-level-security policies only: nobody who is not signed in may call them.
revoke execute on function is_intake_staff(), is_intake_analyst(), owns_intake_case(uuid) from public, anon;
-- The two trigger functions touch no tables, so they can run with an empty search path.
alter function verification_forbid_change() set search_path = '';
alter function letters_are_fixed() set search_path = '';
