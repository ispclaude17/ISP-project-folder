# 03: Governed learning

**What to build:** The checker learns harmless differences under human control. A suggestion appears when the same fragment pair caused `needs_review` in 3 different cases; the model proposes a rule from a closed list of types, seeing only the guarded fragment pair. An analyst previews the rule by replaying it over stored past Runs, then approves, edits its scope or rejects it, with a reason. Medium and high risk rules need a second, different analyst. Approved rules are applied only by code, only to name and address comparison, before similarity is scored, and the result reads "Verified under R-n". Rule sets are versioned, rules can be switched off, and old results never change. The Workspace area gets the Rules screens: suggestions inbox, review with replay, and the approved rule library.

**Blocked by:** 02: Structural checks, failures and the model flag

**Status:** ready-for-agent

- [ ] A hand-written rule applied by code, with no model, turns a name difference into "Verified under R-1" showing rule and approver, and never changes `expired`, `invalid`, `mismatch` or `source_unavailable`, or any identifier check
- [ ] Replay over stored Runs lists what moved, what changed in any other way, and how many planted mismatches are still caught; approval is blocked if an item moves anywhere but to `verified`, or a planted mismatch would become `verified`
- [ ] Every approval, edit and switch-off creates a new rule set version with who, when and why; each result stores the version used; switching a rule off affects future Runs only
- [ ] The suggestion step runs only after 3 different cases show the same fragment pair; a fragment longer than 3 words, or containing a token, digit string or declared person's name, is never sent and gets no suggestion (ADR 0007)
- [ ] Rule types come from the closed list; a suggestion outside it is discarded; the model cannot approve or apply a rule or write `verified`
- [ ] Risk is set by code; medium and high risk need a second, different analyst, and the approver is never the person whose case produced the suggestion; analysts are marked by a role on the staff table
- [ ] Two rules that conflict are refused at approval; if they ever disagree at run time the check is `needs_review` citing both
- [ ] Rules and approvals are protected by row-level security (staff only), tested on real Postgres
- [ ] About 40 reproducible made-up cases (20 honest variants, 20 planted mismatches, expected statuses written down) show false alarms falling after about three approved rules, every planted mismatch still caught; the result is reported as it is, with no target, on our own test data
- [ ] Safety tests: the model cannot produce `verified`; an unapproved rule is never applied; a switched-off rule has no effect; no Run is overwritten; no personal data in logs
