# 02: Structural checks, failures and the model flag

**What to build:** Verification catches what is wrong. Add the cross-identifier checks (GSTIN contains the PAN, state code against the address, PAN holder type against declared type), expiry against the as-of date, Udyam, CIN and LLPIN pattern checks, and declared-against-documents checks. Registry look-ups are retried twice; not found is `mismatch` and unreachable is `source_unavailable`, with a demo-only setting to make one source fail. Intake conflicts become `needs_review` citing both values, and Intake flags pass through. After code finishes, the model may flag fields as suspicious, which can only move `verified` to `needs_review`; a failing model never blocks the Run. The Workspace shows every status and grade, including grey `not_checked` and "partly confirmed" notes.

**Blocked by:** 01: Verify one record end to end

**Status:** ready-for-agent

- [ ] The planted faults each give the right status with a citation: wrong PAN inside the GSTIN, wrong state, expired licence, different address, name from another business, record not found, unreachable source, invalid format
- [ ] The PAN holder-type and GSTIN check-digit checks are labelled "partly confirmed" with their source; the unconfirmed checks listed in the spec are absent
- [ ] Look-ups retry twice; the demo setting that fails one source produces `source_unavailable` after two retries
- [ ] A check declared not applicable by the applicant ends `not_checked` and is never counted as a pass
- [ ] An Intake conflict yields `needs_review` showing both values; Intake flags appear in the result unchanged
- [ ] The model sees only tokens and similarity values; a test proves no full name, address or identifier reaches it
- [ ] A model flag can only move `verified` to `needs_review` (the stand-in model trying to set `verified` or change a failed status has no effect)
- [ ] If the model fails, times out or refuses, the Run completes with "model step skipped" and a reason code; the loop stops at 25 calls, 60 seconds or 20,000 tokens, and the model has its own daily cap
- [ ] No Run is ever overwritten; a manual re-check is stored as a new attempt beside the old one; a request for more documents produces a new Run
- [ ] The Workspace shows all grades, the model flag, similarity and retries in the detail
