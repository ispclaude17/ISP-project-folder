# Onboarding checker: glossary

Words with a specific meaning in this project. Use these terms and no synonyms. Status: Intake terms agreed on 2026-12-19; Verification, Case summary, Decision and Letter terms are added when those agents are grilled.

## Intake

**Case**: One applicant's onboarding of one business. Owned by the case store.

**Run**: One numbered submission of a case. A request for more documents starts a new run. Old runs are kept unchanged.

**Pack**: The set of files uploaded for one run.

**Slot**: The document type an upload is labelled for (for example "GST certificate"). Each document type is its own upload. Code and the model classify the content, and a label that contradicts the content is a `WRONG_DOCUMENT` error.

**Declared**: What the applicant typed at the start of the case: business type, business name, and the list of people with their roles. Contrast with what a document says. Intake keeps both and never compares them. Verification does that.

**Reading**: What Intake extracts from one file: its classified document type, its fields, and where each came from.

**Field**: One named value in a reading, with its document, page, quoted text and read method. An empty field is stored explicitly as empty. The field list per document type is data, in the catalog.

**Read method**: How a field was found: `code` (found by pattern), `model-chose` (the model picked between candidates code found) or `model-quoted` (the model proposed a value with a quote). Audit trail only. There is no confidence score.

**Grounded**: A value whose quote is found in the document text and which sits inside that quote. Only grounded values enter a reading. Everything else stays empty.

**Requirement**: A document, or "at least N of" a set of document types, needed for a business type. Each carries a tag: `RBI` (named in the RBI KYC Direction) or `bank` (general bank practice). Completeness is decided by code.

**Not applicable**: The applicant's recorded reason, from a fixed list, for lacking a requirement. It never stops a case. A requirement tagged `RBI` can only be declared not applicable through its legal alternative (for example Form 60 instead of PAN).

**Flag**: An Intake observation that never stops a case: declared type contradicted by documents, a person found in documents but missing from the declared list, a requirement declared not applicable.

**Application record**: Intake's output and the contract with Verification: case and run, declared values, documents, fields, conflicts (both values kept), requirements, flags. It contains no confidence score and no "verified".

**Token**: An opaque stand-in that code swaps for a pattern-shaped identifier (PAN, GSTIN, CIN, Udyam number, phone, email, Aadhaar) before any model call. Code swaps the real value back afterwards.

**Error**: The only two reasons Intake stops a case. *Wrong or unsupported file*, with reason codes `FORMAT_UNSUPPORTED`, `FILE_TOO_LARGE`, `TOO_MANY_PAGES`, `FILE_CORRUPT_OR_LOCKED`, `FILE_UNREADABLE`, `WRONG_DOCUMENT`; and *Missing required document*, with `REQUIREMENT_MISSING`. A reason names the slot and page, never a document value. An identical re-upload is a notice, not an error.

## Avoid

"Application" and "submission" for a run or the record. "Validation" for what Intake does: Intake sorts and reads, and Verification checks. "Verified" anywhere in Intake: only Verification's code can say it.
