# 02: Real sending, failures and operator control

**What to build:** A real mail backend over plain SMTP, switched on only by the owner's settings, sends the Outbox's Letters. A Letter that cannot be sent is retried up to 3 times and then marked failed and shown to operators; a failure never undoes or blocks a Decision. A flush action sends any Letter still waiting. Analysts can resend a Letter from the Workspace; viewers can only read. The applicant's status page says "we emailed you on <date>".

**Blocked by:** 01: A Letter for every Decision, recorded in the Outbox

**Status:** ready-for-agent

- [x] With SMTP settings present, a Letter is sent and marked sent; with none, behaviour is unchanged from ticket 01 and nothing leaves the machine
- [x] The SMTP backend is tested against a fake SMTP server: the right sender, recipient, subject and both text and HTML parts
- [x] A failing send is retried up to 3 times with a short wait, then marked failed with a reason code (never the address or text) and shown to operators
- [x] A Decision is never undone or blocked by a mail failure
- [x] Flush sends every Letter still waiting once; sending the same Letter twice is impossible
- [x] Analysts can resend a Letter (the same Letter again, not a new Decision); viewers cannot; both are enforced by the route
- [x] The Workspace shows sent, failed, waiting and replaced states and a Resend button for analysts
- [x] The applicant's status page shows when the Letter was emailed
- [x] Credentials come only from settings and are never logged or stored in the database

Notes from building it:
- "Retried up to 3 times" is one first try plus 3 retries (4 attempts), waiting 0.5, 1 and 2 seconds. Every error is retried, including a wrong password; the record keeps only the exception type as the reason (for example SMTPAuthenticationError).
- A new Letter is claimed by whoever writes it (state "sending") so a flush cannot send it at the same time. A Letter left "sending" by a request that died is picked up by a flush after 5 minutes. Taking a Letter is a compare-and-swap on a claim count, so two takers cannot both win.
- Letters already "recorded" before SMTP was switched on are not sent by a flush (they were never meant to go); an analyst can press "Send again" on any one of them.
- The SMTP backend is tested against a small local mail sink (`scripts/mail_sink.py`), not a real provider; the STARTTLS and SSL paths are tested with a stand-in client, not a real TLS server. Never tried against a real provider.
- The demo stack now sends to that local sink and keeps each email as a file in `checker/.demo-data/mail`, so "sent" is real SMTP but nothing leaves the computer.
- The stand-in for Supabase had a bug (an update returned empty columns); fixed and tested.
- Settings: LETTER_SMTP_HOST, LETTER_SMTP_PORT (587), LETTER_SMTP_USER, LETTER_SMTP_PASSWORD, LETTER_SMTP_SECURITY (starttls, ssl or none).
