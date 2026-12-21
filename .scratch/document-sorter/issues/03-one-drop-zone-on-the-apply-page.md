# 03: Drop every document in one place on the Apply page

**What to build:** After declaring, the applicant drops all files at once. Each file shows what it was understood to be (editable), unsorted files show a type/person picker, "not needed" files say so, and the usual missing list updates. The per-slot boxes stay below as a fallback. Applicants never see Verification results.

**Blocked by:** 01, 02

**Status:** ready-for-agent

- [ ] Dropping the made-up clean set (any order) fills every requirement and allows submitting
- [ ] A file the AI got wrong can be re-assigned from the list
- [ ] Unsorted and not-needed files are shown with a reason and never block submitting a complete pack
- [ ] Files are sent a few at a time so each request stays short
