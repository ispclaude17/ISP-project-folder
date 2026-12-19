# 0002. The model reads documents; code grounds every value

Status: accepted, 2026-12-19. Supersedes "the model never sees personal identifiers and never sets a value" in `01-Intake-agent`.

## Context
The team wants Intake to be an AI agent that does the reading. The plan limited the model to choosing between candidates code had found.

## Decision
- One bounded model call per document classifies it and proposes fields. It may not invent or fill anything missing.
- Pattern-shaped fields (PAN, GSTIN, CIN, Udyam number, dates, phone, email, pincode) are found by code. Code swaps identifier values for tokens before the call and the model only says which token is which.
- Free-text fields (names, addresses) are proposed with page and quote. Code accepts a value only if the quote is in the document text and the value is inside the quote. Otherwise the field stays empty.
- Names and addresses are visible to the model in v1. This is accepted because all data is made up (ADR 0003). A real pilot needs a bank-approved model setup.
- The model never decides completeness and never sets a status.
- Limits per document: the plan's caps (25 calls, 60 seconds, 20,000 tokens), one retry on a bad response. A failed call leaves fields empty and passes the document on.

## Consequences
A stand-in model that lies must produce empty fields (safety test). Every field is tagged `code`, `model-chose` or `model-quoted`. Model name is a setting; start with a small fast model and run the one live check on a larger one.
