# 0003. Files and records stored in Supabase; made-up data only

Status: accepted, 2026-12-19. Supersedes "read in memory, nothing is stored" in `01-Intake-agent`.

## Context
The hand-off to Verification, Run 2 and source-page highlights all need the files. The site is a college-expo demo on Vercel.

## Decision
- Intake stores nothing and logs no document text. The case store (Supabase database and a private bucket, one folder per case, short-lived signed links) holds files and records.
- Applicants sign in and see only their own data (row-level security). Operators see only what Verification sends them. Staff roles live in a database table, not in the page.
- The site shows a banner: made-up data only, do not upload real documents. Nothing here is for real customers or a real bank.
- A real pilot would need a bank agreement, a retention policy and a deletion feature.

## Consequences
The "no documents stored" rule is replaced by "Intake stores nothing; the case store holds files for made-up data". The separate Intake hand-off screen is dropped. The Verification grid cites document and page and opens the highlighted source.
