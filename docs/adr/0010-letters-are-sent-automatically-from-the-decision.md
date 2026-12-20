# 0010. Letters are sent automatically from the Decision, and the model never sees the reason

Status: accepted, 2026-12-20. Replaces the "analyst reviews and sends" design in planning document 05.

## Context
Applicants must be told the outcome of their application. The planning documents had an analyst review and press Send on every letter. Since ADR 0009 the agent decides verified and low-risk applications itself, so a review step on the email would put a person back into cases no person was meant to touch. The operator's reason is free text and can contain names or addresses.

## Decision
- A **Letter** is created and sent automatically, once per Decision, as soon as the Decision is recorded (approved, rejected, or more documents needed). Nothing else triggers an email.
- Code builds the Letter from the Decision only: the business name, the outcome, the reason the applicant is allowed to read, and the link back to the Apply page. The model may only word a short opening and closing around fixed slots, and it never sees the reason, the business name, the address or the applicant's email. Code screens the finished text (no tier, check result, flag, score, other person's details or analyst note) and uses a fixed template if the model fails, is refused, is over its daily cap, or breaks a rule.
- Every Letter is written to the Outbox before any sending is tried. By default the Outbox is the only backend: Letters are stored and shown to operators but nothing leaves the machine. Real sending (plain SMTP, from settings) is switched on only by the owner with their own settings.
- Sending is retried up to 3 times, then marked failed and shown to operators, who can resend. A mail or model failure never undoes or blocks a Decision.
- A Letter for a reopened Decision says it replaces the earlier one. A Letter's wording is fixed once written; only its sending status changes.

## Consequences
- Applicants can be told "approved" or "rejected" with no person having read the email. That is acceptable only on made-up data (ADR 0003) and a real bank would need its own sign-off.
- The Letter reads a little more templated because the model never sees the facts. The cost is accepted so that no personal text from an operator's reason reaches the model.
- Operators see every Letter and can resend, but cannot edit one or change the address.
- Switching on real sending is the point where this stops being a demo, so it is a deliberate step the owner takes, not a default.
