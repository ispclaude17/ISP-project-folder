# 02: An unsorted file can be placed by hand

**What to build:** For an unsorted file the applicant can choose a document type (and person where needed). The file is read under that choice; if the content clearly says another type it is a `WRONG_DOCUMENT` error naming the file, otherwise it lands in the slot.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] Picking the right type places the file and clears it from unsorted
- [ ] Picking a type the content clearly contradicts gives `WRONG_DOCUMENT`
- [ ] Picking when the reader cannot classify the file accepts the pick (label only), as today
- [ ] `WRONG_DOCUMENT` tests and wording updated to the new meaning
