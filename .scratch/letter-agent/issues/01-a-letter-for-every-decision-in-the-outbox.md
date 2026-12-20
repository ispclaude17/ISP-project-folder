# 01: A Letter for every Decision, recorded in the Outbox

**What to build:** Every Decision, whether the agent's or an operator's, creates one Letter the moment it is recorded. Letters use three fixed templates (approved, rejected, more documents needed), insert the Decision's reason word for word, and for "more documents" link back to the Apply page. A Letter for a reopened Decision says it replaces the earlier one. Code screens every Letter for internal detail. The Letter is written to the Outbox first; the default backend only records it, so nothing is sent. Operators see each application's Letters in the Workspace; applicants can read their own. The operator's decision form tells them the applicant will read the reason.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [x] Approving, rejecting or requesting documents (by the agent or an operator) creates exactly one Letter for that Decision; recording the same Decision's Letter twice never creates a second
- [x] The three templates give the right subject (naming the business) and body: outcome, the reason word for word, and for "more documents" the link to the Apply page; sender, site address and footer come from settings
- [x] A Letter for a reopened Decision says it replaces the earlier one and gives its date
- [x] The screen rejects any Letter that contains the tier, a check result, flag, score, another person's details or an analyst note (the agent's own Decisions and the operator's reason pass; tests prove the forbidden text is caught)
- [x] The Letter is written to the Outbox before sending is tried; the default backend records it as recorded and sends nothing
- [x] A failure creating or recording a Letter never undoes or blocks the Decision
- [x] The contact email is copied onto the Letter as it was at the time; the email address and Letter text are never written to logs
- [x] A Letter's wording cannot be changed after it is written; staff read all Letters, an applicant reads only their own, only the service writes (tested on real Postgres)
- [x] The Workspace shows an application's Letters (address, time, exact text, state, replaces); the operator's decision form warns that the applicant will read the reason

Notes from building it:
- The default backend only records a Letter (state "recorded"); nothing is sent. Real sending is ticket 02.
- A Letter replaces the previous one only when it is for the same Run (a reopen). A Decision on a new Run starts a fresh Letter.
- The fixed wording and the settings (footer) are screened; the business name and the reason are inserted word for word and are not screened, because the applicant is meant to read them.
- Applicants can read their own Letters in the database, but no applicant screen shows them yet (ticket 02 adds "we emailed you on ...").
- A Letter is skipped, with only a code in the log, if the case has no valid contact email (older cases created before the email became compulsory).
- Settings: LETTER_FROM_NAME, LETTER_FROM_ADDRESS, APPLICANT_SITE_URL (default http://localhost:5183), LETTER_FOOTER.
