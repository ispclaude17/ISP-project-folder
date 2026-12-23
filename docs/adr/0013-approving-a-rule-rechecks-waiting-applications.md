# 0013. Approving a rule re-checks waiting applications and approves the clean ones

Status: accepted, 2026-12-23.

## Context
An approved rule only affected applications handed over afterwards, so those already waiting for an operator never changed.

## Decision
After a rule is approved, the Rules screen re-checks every undecided application that the approved rules would change, and an operator can run the same thing from a button. A re-check is a new attempt on the same Run; old results are kept. The agent approves those that would now be approved at hand-over (ADR 0009) and tells the applicant (ADR 0010). It never rejects or asks for documents here: anything else stays with the operator.

## Consequences
Approving a rule can approve accounts without anyone opening them. Acceptable only for made-up data (ADR 0003). Switching a rule off does not undo these approvals.
