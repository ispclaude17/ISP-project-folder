# 0007. The model sees short name fragments, only to suggest rules

Status: accepted, 2026-12-19.

## Context
Governed learning needs the model to propose rules such as "Pvt." = "Private". Elsewhere the model sees only opaque tokens (ADR 0002). Showing business-name fragments loosens that, and a fragment of a business name can be part of a person's name.

## Decision
The suggestion step sees only the two differing fragments, never a full name or address. Code sends a fragment only when it is a word-level difference of at most 3 words and contains no token, no digit string and no word from the declared people list. Anything else stays a plain `needs_review` item with no suggestion. Elsewhere in Verification the model still sees only tokens and similarity values.

## Consequences
Some real differences never get a suggestion; analysts clear them by hand. A safety test asserts that no full name, address or identifier reaches the model. This is acceptable only for made-up data (ADR 0003).
