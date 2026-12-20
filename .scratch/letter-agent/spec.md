# Letter agent: spec

Status: agreed by grilling on 2026-12-20. Terms (Letter, Outbox, Decision) are in `CONTEXT.md`; the decision is ADR 0010. It replaces the "analyst reviews and sends" design in planning document 05.

## What it is
When a Decision is recorded (approved, rejected, or more documents needed), the agent sends the applicant one **Letter** by email. Code builds the Letter from the Decision only. The model may only word a short opening and closing. Nothing else triggers an email: "being checked" stays on the status page.

## When and where it runs
- In the same request that records the Decision, for both the agent's own decisions (at hand-over) and an operator's (the decide route), in the same Python service (ADR 0008).
- The Letter is written to the **Outbox** before any sending is tried, so nothing is lost if the request dies. A flush action sends any Letter still waiting; analysts can run it.
- Exactly one Letter per Decision, never two.

## What a Letter contains
- Subject fixed per outcome and naming the business, for example "Your application for <business> was approved".
- Plain text and simple HTML: the business name, the outcome, the reason the applicant may read, and for "more documents" a link to the Apply page (the applicant logs in as normal; no special login links). A footer says this is a demo project on made-up data.
- The reason is the Decision's reason word for word: the agent's fixed phrases, or what the operator typed. The operator's form warns that the applicant will read it.
- Never the tier, check results, flags, scores, other people's personal details or analyst notes. Code screens the finished text for this.
- A Letter for a reopened Decision says it replaces the earlier one (with its date).
- Sender name and address, the applicant site address, and the footer come from settings.

## The model
Only the wording of a short opening and closing, placed around fixed slots. It sees only the outcome. It never sees the reason, the business name, the address or the applicant's email. Code inserts the facts. If the model fails, is refused, is over its own daily cap, or its text fails the screen, the fixed template is used instead; a failing model never stops the email.

## Sending
- Default backend: the Outbox only. The Letter is recorded and shown to operators, nothing leaves the machine.
- Real backend: plain SMTP (host, port, user, password from settings), switched on only by the owner. Tested against a fake SMTP server.
- Failure: retried up to 3 times with a short wait, then marked failed and shown to operators. A mail or model failure never undoes or blocks the Decision.

## Operators and applicants
- Staff see every Letter on the application (address, time, exact text, sent, failed, waiting or replaced). Analysts can resend (the same Letter again, not a new Decision); viewers read only. The contact email cannot be edited.
- An applicant can read their own Letters; the status page says "we emailed you on <date>".

## Stored
One row per Decision: the address as it was at the time, subject, text, status, attempts, and a pointer to the Letter it replaces. The wording is fixed once written; only the sending status changes. Staff and the case's owner can read; only the service writes.

## Tests (seams agreed in grilling)
1. Composing a Letter: Decision in, finished Letter out (screening, fallback, replaces-earlier wording, no internal detail).
2. Sending, through a stand-in mailer: one per Decision, retries, failure never undoes a Decision, resend, flush.
3. Row-level security on real Postgres, including that a Letter's wording cannot be changed.
4. The operator route: resend and flush are analyst-only.
The model client is tested only against a fake.

## Done when
Every Decision produces the right Letter exactly once; the Outbox shows it; real SMTP can be switched on by settings; no Letter contains anything internal.
