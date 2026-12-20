# 0009. The agent decides verified and low-risk cases; operators decide the rest

Status: accepted, 2026-12-20. Changes the earlier rule that "a person always decides" (README, spec).

## Context
Until now Verification only showed results and every case waited for an operator. The owner wants four tiers (verified, low, medium, high risk), with the agent deciding the first two and operators the last two.

## Decision
- Code sets the tier from the check results, never the model. Worst finding decides: **verified** (every check verified or not applicable, no Intake conflict or flag); **low** (only name or address closeness needing review); **medium** (source unavailable, expired document, Intake conflict or flag, a model flag, or any other review item); **high** (any `mismatch` or `invalid`, a record not found, or two or more medium findings).
- **Verified** cases are approved automatically. **Low** cases are approved if every close difference is at or above a closeness floor (default 0.92 for names, 0.85 for addresses; a one-word change such as Foods for Goods stays below it), otherwise the agent requests additional documents. The agent never rejects. Medium and high cases wait for an operator, who can approve, request documents or reject.
- Every decision is stored as a new row (who, tier, reason, time) and never changed. An operator can reopen an automatic decision by recording a new one with a reason; an operator's own decision is final. The applicant sees any decision at once.
- A request for documents opens a new Run for the case, so the applicant can upload and hand over again.

## Consequences
- Bank accounts can now be approved without a person looking at the case. This is acceptable only for made-up data (ADR 0003); a real bank would need its own sign-off on the rules, thresholds and the regulator's expectations.
- Tier rules and the closeness floor are plain code and settings, tested at one seam, so they can be tightened without touching the model.
- A switch to turn automatic decisions off was offered and not chosen. Adding one is a small change.
