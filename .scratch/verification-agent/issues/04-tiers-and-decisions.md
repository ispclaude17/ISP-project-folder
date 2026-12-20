# 04: Four tiers and decisions

**What to build:** Every handed-over Run gets a tier (verified, low, medium, high) set by code from the check results. The agent approves verified Runs by itself and decides low-risk Runs (approve, or request additional documents when a difference is not close enough); medium and high wait for an operator. Operators can approve, request additional documents or reject from the Workspace, and can reopen an automatic decision with a reason. The applicant sees any decision at once, and a request for documents opens a new Run. See ADR 0009.

**Blocked by:** 03: Governed learning

**Status:** ready-for-agent

- [x] The tier is set by code: verified, low, medium, high follow the rules in ADR 0009; a check the model flagged is medium at least; two medium findings make a case high
- [x] A verified Run is approved automatically with the reason recorded; a low-risk Run is approved when every difference is at or above the closeness floor, otherwise additional documents are requested; the agent never rejects and never decides medium or high
- [x] Every decision is stored as a new row with who, tier, reason and time; nothing is updated or deleted; the latest is the current decision
- [x] An operator (analyst role) can approve, request documents or reject a Run with a reason; viewers cannot; an operator's own decision is final; an automatic decision can be reopened with a reason
- [x] A request for documents opens a new Run for the case
- [x] The applicant's status shows the decision, and for a request for documents what to provide
- [x] The Workspace separates Runs by tier, shows who decided, and has the decision controls
- [x] Row-level security: staff read all decisions, an applicant reads only their own case's; only the service writes
- [x] No personal data in logs; a failure in deciding never undoes the hand-over
  - Honest notes: the agent's low-risk "request documents" reason is a fixed phrase (name or address), not tailored to what differs. A reopened automatic "request documents" decision cannot undo the new Run already opened for the applicant: both decisions stay on record and the applicant sees the latest. Tier rules and the 0.85 closeness floor are my choices from your answers, not tuned on data, and an expired document is medium risk (so an operator decides it) even though the agent may ask for documents on low-risk name/address cases. The on/off switch for automatic decisions was offered and not chosen.
