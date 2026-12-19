# 01: Know what is missing (`assemble`, requirements catalog, Vercel spike)

Spec: `.scratch/intake-agent/spec.md`. Decisions: ADR 0001, 0004, 0005. Terms as in `CONTEXT.md`.

**What to build:** Given a declared business type, a people list and hand-made readings, a command prints the application record: every requirement met, missing or not applicable (each tagged RBI or bank), "at least N of" sets, flags, and both values kept when documents conflict. Completeness is decided by code alone. The behaviour matches the validated logic prototype (`prototype/PROTOTYPE-assemble-logic.html`, throwaway): a file counts toward every requirement naming its slot; changing the declared type keeps uploads and recalculates; not applicable is refused for an RBI requirement unless the reason is its legal alternative (unregistered firm, Form 60 instead of PAN), and bank requirements take a short fixed reason list; after hand-over, changes need a new run.

Also produces the answer to one open risk: whether OCR and the PDF reader fit and run fast enough on Vercel. Record the result in ADR 0004, and if it fails, record the container-host fallback.

**Blocked by:** None (can start immediately).

**Status:** in-progress (code done; Vercel deploy check open)

- [x] Python project `checker/` with pytest and mypy strict passing
- [x] Requirements catalog is data, for sole proprietorship, partnership, LLP, private limited and OPC, each requirement tagged RBI or bank, with a note that RBI paragraph numbers are to be checked against the RBI PDF
- [x] `assemble` reports met, missing and not applicable, including "at least N of" sets and per-person identity document and personal PAN
- [x] Not-applicable accepted or refused by tag, with fixed reason codes, and recorded as a flag
- [x] Flags for declared-type mismatch and a person named in documents but missing from the declared list; conflicting values keep both
- [x] Safety test: a stand-in model claiming "complete" changes nothing (mutation-checked)
- [x] The record carries no confidence score and no "verified"
- [x] Vercel spike: bundle size and OCR timing measured and written into ADR 0004 (done, partial: not yet deployed to Vercel)
- [ ] Vercel spike: deploy one endpoint with the lean install and confirm build and cold-start (needs the owner's Vercel login)

## Comments

2026-12-19, prototype verdict: logic feels right across six scenarios (clean partnership; sole proprietor "any 2 of" with one Udyam file counting twice; bad files never losing earlier uploads; type-mismatch and unlisted-person flags; not applicable allowed or refused by tag; conflicting names kept side by side). The pure `Intake` module in the throwaway prototype is the part to port to Python. Prototype is uncommitted at `.scratch/intake-agent/prototype/PROTOTYPE-assemble-logic.html`.
