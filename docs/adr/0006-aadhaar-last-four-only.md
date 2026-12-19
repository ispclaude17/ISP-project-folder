# 0006. Aadhaar: keep only the last four digits

Status: accepted, 2026-12-19.

## Context
Identity documents are needed per person. Aadhaar numbers are sensitive and the plan had no rule.

## Decision
Accept Aadhaar, passport, driving licence and voter ID. Code never lets a full 12-digit Aadhaar number into the record, a log or a model call; only the last four digits are kept. Tokenisation (ADR 0002) covers it before any model call. The uploaded file stays in the private bucket unchanged, acceptable only for made-up data (ADR 0003).

## Consequences
NREGA job card and NPR letter are deferred. A safety test asserts that no 12-digit number reaches the model, logs or record.
