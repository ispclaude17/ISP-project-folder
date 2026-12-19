# Verification agent: spec

Status: agreed by grilling on 2026-12-19. Terms are in `CONTEXT.md` (Verification section); decisions in ADR 0007 and 0008. Governed learning is in v1.

## What it is
For each Run, Verification takes the application record from Intake and ends every required **check** with exactly one **check status**, each with a **citation**. Code decides every status. Only code can set `verified`. The model can only move a `verified` check to `needs_review`.

## Start, place, who sees it
- Starts automatically when Intake hands a record over. Runs in the same Python service (ADR 0008). Results are stored in new Supabase tables.
- Applicants never see Verification results. Operators see them in the **Workspace** tab, in the "evidence by document" layout (variant C of the UI prototype; the other variants are on the branch `prototype/verification-ui`). Staff-only through row-level security.
- One Run number for the whole case. A request for more documents is a new Run with a fresh full Verification. A manual re-check is a new attempt kept beside the old one.
- As-of date = the day Verification starts, stored on the Run (a setting may override it for repeatable demos).

## Checks
Built by code from the application record and a catalog (data, tagged `RBI` or `bank`). A check with no data ends `not_checked`, never silently missing.
- Format/checksum: PAN, GSTIN (structure and check digit, labelled "partly confirmed"), CIN, Udyam, LLPIN (pattern only).
- Cross-identifier: GSTIN contains the PAN; GSTIN state code matches the address state; PAN holder type (4th letter, "partly confirmed") matches the declared business type.
- Registry look-ups: PAN, GSTIN, registration record exist and agree with the documents.
- Consistency: business name and address agree across documents; declared name and people agree with documents; partner names against identity documents.
- Expiry against the as-of date.
- Dropped from v1 (unconfirmed, `docs/research/identifier-formats.md`): PAN last-character check, CIN company-type and state validation, Udyam block meanings.
- Intake output is carried forward: an Intake conflict becomes `needs_review` citing both values; Intake flags pass through unchanged. `unreadable_document` no longer exists (Intake stops unreadable files).

## Statuses and grades
`verified`, `mismatch`, `invalid`, `expired`, `needs_review`, `source_unavailable`, `not_checked`. Grades: Verified, Needs review, Failed; `not_checked` is its own grey grade, never a pass.

## Sources
A pretend registry in Supabase (PAN, GSTIN, registration records, made-up), behind a `Registry` interface. Look-ups are retried twice; not found = `mismatch`; unreachable after retries = `source_unavailable`. A demo-only setting makes one source fail. Registry data is unreadable by applicants.

## Matching
Names and addresses are normalised by a fixed list in code, then given a **similarity** by a token-based measure. Starting bands (settings, tuned on the test cases): names 0.95 / 0.70, addresses 0.90 / 0.60. The analyst sees the two values side by side and the status; the number is in the detail.

## Model (v1)
One job: after code finishes, the model gets the tokenised comparison table and may flag fields as suspicious with a reason. Default `claude-haiku-5-5` (setting `VERIFICATION_MODEL`), own daily cap counter. Loop fuse: 25 calls, 60 s, 20,000 tokens. A failing or refusing model never blocks a Run: the run records "model step skipped" with a reason code.

## Governed learning
- **Suggestion**: model proposes a rule from a fragment pair after the same difference caused `needs_review` in 3 different cases. Types come from a closed list (abbreviation, spacing, word order, known spelling variant). Fragments only, with the guards in ADR 0007.
- **Approval**: any analyst for low risk; a second, different analyst for medium or high risk; never the person whose case produced the suggestion. Risk is set by code from type and scope.
- **Scope**: field kind (name, address, either), optional business type; default narrowest; widening raises risk.
- **Replay** over all stored past Runs before approval. Blocked if any item moves from `needs_review` to anything but `verified`, or if a planted-mismatch case would become `verified`.
- **Apply**: only by code, only to name and address comparison, before similarity is scored. Never changes `expired`, `invalid`, `mismatch`, `source_unavailable`; never touches an identifier check. Result is "Verified under R-n" with the approver.
- **Conflicts** between rules are refused at approval; at run time any remaining disagreement gives `needs_review` citing both.
- **Versions**: every approval, edit or switch-off makes a new rule set version; every result stores the version used; old results never change.

## Privacy and logs
Full values live in the database and appear to operators, never in logs, errors or model calls. A log line carries only check id, status code and Run id. The model sees only tokens and similarity values (plus fragments for suggestions).

## Test data and seams
About 40 reproducible made-up cases from a seed script: 20 honest variants, 20 planted mismatches, each with the expected status of every check written down. Tests at three seams: `verify` (record, as-of date, registry, rules, model), `Registry`, and the rule lifecycle; plus row-level-security tests on real Postgres like Intake's. Everything else is tested through `verify`.

## Done when
A made-up application shows verified, needs-review and failed results, each with a citation, in the Workspace. On the 40 cases, false alarms fall after about three approved rules and every planted mismatch is still caught. This is a result on our own test data, not a real-world benchmark.

## Not in this spec
Case summary, analyst decision and client letter (later agents). Real registries (none has an open API; see the research file).
