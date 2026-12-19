# 01: Verify one record end to end

**What to build:** When Intake hands over a clean application record, Verification runs automatically and an operator can open the result in the Workspace tab. Code builds the full list of checks from the catalog for the case's business type and runs identifier format and checksum checks, registry look-ups against the made-up registry, and name and address agreement across documents using normalisation, similarity and the starting bands. Every check ends with exactly one status and one citation. Results are stored per Run with the as-of date, and the Workspace shows them in the "evidence by document" layout. A check with no data ends `not_checked`.

**Blocked by:** None (can start immediately). Intake tickets 01 to 03 are done.

**Status:** built and tested locally; two criteria open (see comments); not tried on a live Supabase project

- [x] Handing over a complete Intake record starts one Verification Run with an as-of date, with no operator action
- [x] The made-up registry holds the clean Sharma Traders records and sits behind a `Registry` interface; applicants cannot read it
- [ ] The catalog (data) lists checks per business type, tagged RBI or bank; every listed check ends with a status, and none is skipped
- [x] A clean made-up record gives `verified` on every check, each with a citation (document page or registry record)
- [x] Names and addresses are normalised, scored with a similarity, and mapped to statuses with the starting bands from settings; a near-identical name gives `needs_review`
- [ ] Only code can set `verified` (a test with a scripted stand-in model proves it)
- [x] Results are stored in new tables with row-level security: operators (staff) can read them, applicants cannot; tested on real Postgres like Intake's rules
- [x] The Workspace tab shows a stored Run's result in the evidence-by-document layout, replacing the made-up preview row
- [x] Tests at the `verify` seam and the `Registry` seam; strict type check clean; no PAN, GSTIN, name or address in captured logs

## Comments

- Built test-first at the `verify` and `Registry` seams. 141 tests pass, mypy strict clean. Seven deliberate breaks (not-found counted as verified, missing document counted as a pass, identifier written to the log, GSTIN check character skipped, a Verification crash undoing the hand-over, applicants able to read checks, unrestricted status column) each made a test fail, then were restored.
- **Open: "catalog lists checks per business type".** The catalog is one list for every business type; a check with no matching document ends `not_checked`. Per-type applicability is not implemented. Decide whether it is needed before ticket 02.
- **Open: "only code can set verified (stand-in model)".** There is no model call in this ticket, so the test cannot exist yet. It arrives with the model flag in ticket 02.
- The matching bands are read from `VERIFICATION_NAME_VERIFIED`, `_NAME_REVIEW`, `_ADDRESS_VERIFIED`, `_ADDRESS_REVIEW` (defaults 0.95/0.70/0.90/0.60). They are untuned: no test cases beyond the unit ones exist yet.
- The check that logs must not carry values found a real leak while writing it (a partner's name inside a check id in a log line). Fixed.
- Workspace: real runs come from `verification_runs` and `verification_checks`, staff only. The made-up preview row is gone. Rendered with a real faulty result from `verify`, not read from a live Supabase project.
- Hand-over starts Verification inside `handle_submit`. A failure there is logged by code only and never undoes the hand-over. A queued job (ADR 0008 fallback) is not built.
- Needs the owner: run `supabase/02-verification-schema.sql` and `03-seed-registry.sql` in Supabase; nothing here was run against the live project.
