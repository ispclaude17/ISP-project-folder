# 02: Read one file (`read_document`)

Spec: `.scratch/intake-agent/spec.md`. Decisions: ADR 0002, 0004, 0006. Terms as in `CONTEXT.md`.

**What to build:** Given a generated PDF, JPG or PNG and a slot, Intake returns a grounded reading or an error with a fixed reason code, using a scripted stand-in model. A command reads a whole generated Sharma Traders partnership pack (seven documents plus an identity document and PAN per partner) and the fault cases, and prints each reading or error. Covers: the format, size (10 MB) and page (20) limits; text extraction from the PDF text layer and local OCR for photos and scans (English only); code finding pattern-shaped fields and swapping identifiers for tokens before any model call (Aadhaar last four only); one bounded model call that classifies and proposes fields with quotes; grounding, so a value enters the reading only if its quote is in the document text and the value is inside it; replace-and-keep-history on a second upload; results cached by file hash.

**Blocked by:** 01 (Know what is missing).

**Status:** done (code and tests); real model client is ticket 03

- [x] Script generates the test packs (clean pack and each fault) as PDFs and JPGs; no `demo-docs` used
- [x] Each fault gives the right code: `FORMAT_UNSUPPORTED` (lists PDF, JPG, PNG), `FILE_TOO_LARGE`, `TOO_MANY_PAGES`, `FILE_CORRUPT_OR_LOCKED`, `FILE_UNREADABLE`, `WRONG_DOCUMENT`; an identical re-upload is a notice
- [x] One JPG goes through OCR end to end
- [x] Safety: a lying stand-in model leaves the field empty (mutation-checked)
- [x] Safety: a spy stand-in shows no PAN, GSTIN, phone, email or full Aadhaar number in anything sent to the model (mutation-checked)
- [x] Safety: no document text in logs; a failing or refusing model leaves fields empty and passes the document on
- [x] Every field carries its document, page, quote and read method (`code`, `model-chose` or `model-quoted`)
- [x] A label that contradicts the content gives `WRONG_DOCUMENT` and keeps earlier uploads
- [x] A replaced file stays in history and the reading points at the latest
- [x] mypy strict and all tests pass

## Comments

2026-12-19, built test-first at two seams: `read_document` and `Pack` (a small class that holds one current file per slot, the history, and the hash cache). 53 tests pass across the ticket and ticket 01, mypy strict clean. Mutation checks: break grounding, send untokenised pages to the model, stop masking Aadhaar, log field values, skip the classification check. Each was caught by its own test, then restored.

Things to know:
- The real OCR test runs RapidOCR (needs the `ocr` extra; skipped if not installed).
- A real photo of the GST certificate lost its printed heading and the spaces between uppercase words. Grounding ignores whitespace, and the stand-in classifies from labels when the heading is missing. The real model prompt in ticket 03 must classify from the whole content, not the heading.
- Limits not enforced in code yet: the 60-second cap per document (needs the real client) and the 25-call cap (one call per document, one retry, so it cannot be reached). The 20,000-token budget is a rough characters/4 estimate.
- OCR runs only when no page of a PDF has a text layer. A PDF mixing text pages and scanned pages is read as text only.
- Demo: `.venv/bin/python -m tests.demo_pack` from `checker/`.
