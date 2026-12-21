# Onboarding checker: glossary

Words with a specific meaning in this project. Use these terms and no synonyms. Status: Intake terms agreed on 2026-12-19; Verification terms started on 2026-12-19 (rule terms added; the model's loop, privacy, demo data and testing still to grill); Case summary, Decision and Letter terms are added when those agents are grilled.

## Intake

**Case**: One applicant's onboarding of one business. Owned by the case store.

**Run**: One numbered submission of a case. A request for more documents starts a new run. Old runs are kept unchanged.

**Pack**: The set of files uploaded for one run.

**Slot**: A place in a Pack for one document type, or one document type for one named person (for example "GST certificate", or "PAN card of Reena Shah"). The applicant no longer picks a slot: the sorter fills it from what the file says it is. A manual pick is only used for an Unsorted file.

**Sorter**: The step of Intake that reads each uploaded file, classifies its content, and puts it in a slot. Documents of a person go to the declared person whose name on the document matches after normalising; a close but not exact name is never attached on its own.

**Unsorted**: A file the sorter did not place: it could not tell the document type, the type needs a person it could not match, or the same file's type is not needed for the business type (listed as "not needed", never an error). The applicant picks a type or person by hand. If the content clearly contradicts the pick, it is a `WRONG_DOCUMENT` error.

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

**Error**: The only two reasons Intake stops a case. *Wrong or unsupported file* (`WRONG_DOCUMENT` now means the applicant picked a type for an Unsorted file and the content clearly contradicts it), with reason codes `FORMAT_UNSUPPORTED`, `FILE_TOO_LARGE`, `TOO_MANY_PAGES`, `FILE_CORRUPT_OR_LOCKED`, `FILE_UNREADABLE`, `WRONG_DOCUMENT`; and *Missing required document*, with `REQUIREMENT_MISSING`. A reason names the slot and page, never a document value. An identical re-upload is a notice, not an error.

## Verification

**Check**: One required comparison or look-up on an application record (for example "GSTIN check digit", "GSTIN holder PAN equals the PAN on the PAN card", "business name agrees across documents"). Code builds the full list of checks for a Run from the catalog, tagged `RBI` or `bank`. Every check ends with exactly one status.

**Check status**: `verified`, `mismatch`, `invalid` (wrong format or check digit), `expired`, `needs_review`, `source_unavailable`, `not_checked` (no data to check, for example a document declared not applicable). Only code can set `verified`.

**Grade**: How a status is shown: Verified, Needs review, Failed. `not_checked` is shown as its own grey grade, never as a pass.

**Source**: Where a check looks a value up. In this project a pretend registry (PAN, GSTIN, registration records) holding made-up records.

**As-of date**: The date a Run's checks are judged against, such as expiry. It is the day Verification starts, stored on the Run.

**Similarity**: A number from code, from comparing two normalised names or addresses. Deterministic and reproducible. It is not model confidence. Bands turn it into a status.

**Citation**: The exact document page or registry record a check result rests on. Every check carries one.

**Model flag**: A model's reason for moving a `verified` check to `needs_review`. The only power the model has over a status.

**Rule**: A person-approved rewrite of a harmless name or address difference (for example "Pvt." = "Private"), from a closed list of types: abbreviation, spacing, word order, known spelling variant. Applied only by code, only to name and address comparison, before similarity is scored. Has a field kind (name, address or either), an optional business type, and a risk level set by code. It can never change `expired`, `invalid`, `mismatch` or `source_unavailable`, and never touches an identifier check.

**Suggestion**: A rule proposed by the model from a fragment pair that caused `needs_review` in at least 3 different cases. Waits in an inbox. It is not a rule until a person approves it.

**Rule set version**: The numbered state of all rules. Every approval, edit or switch-off makes a new version. Every check result stores the version used, so old results never change.

**Replay**: Running a rule over stored past Runs to show what would move, before approval. Approval is blocked if an item moves away from `needs_review` to anything but `verified`, or if a planted-mismatch case would become `verified`.

**Verified under a rule**: A check that reached the verified band only because an approved rule rewrote a fragment. Shown with the rule id and its approver.

**Re-check**: A manual repeat of Verification on the same Run's record. It creates a new attempt kept beside the old one. A request for more documents is not a re-check: it is a new Run.

## Avoid

"Application" and "submission" for a run or the record. "Validation" for what Intake does: Intake sorts and reads, and Verification checks. "Verified" anywhere in Intake: only Verification's code can say it.
"Score" for a model's confidence: Intake has none; Verification has **Similarity**, from code. "Verification run" for a separate numbering: there is one Run number for the whole case. "Source of truth" for the pretend registry.

**Tier**: The risk grade of a handed-over Run, set by code from the worst finding: verified, low, medium or high. Never set by the model.

**Decision**: What happens to the application: approve, request additional documents, or reject. Made by the agent for verified and low-risk Runs and by an operator for the rest. Stored as a new record each time (who, tier, reason, time); a request for documents opens a new Run.

**Reopen**: An operator recording a new decision over an automatic one, with a reason.

**Letter**: The email an applicant receives about a Decision (approved, rejected, or more documents needed). Sent automatically, once per Decision, as soon as the Decision is recorded. Built by code from the Decision only: the business name, the outcome, the reason the applicant is allowed to read, and for a request for documents what to provide. The model may only word it; code screens the result and falls back to a fixed template. A Letter never contains the tier, check results, flags, scores, other people's details or analyst notes. The Letter for a reopened Decision says it replaces the earlier one. Not sent for anything else: "being checked" stays on the status page.

**Outbox**: The record of every Letter: to whom, which Decision, the exact text, and whether it was sent. By default Letters are only recorded here and shown to operators; a real mail provider is switched on separately by the owner.
