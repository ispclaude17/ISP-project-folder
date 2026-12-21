# 01: The sorter places each file in its slot by content

**What to build:** A file uploaded to a case without a slot is read, classified, and placed in the right slot: document type from its content, and for personal documents the declared person whose normalised name matches exactly. Types not needed for the business type are reported as "not needed" (except accepted supporting documents). Unclassifiable or unmatched files are reported as unsorted, with a pre-selected person when the name is close. Repeats replace as before. This is the backend and API only, tested with the stand-in reader.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] A clean pack of mixed files in any order sorts into the same readings as the labelled upload
- [ ] A person's documents attach only on an exact normalised name match; a close name comes back unsorted with that person suggested
- [ ] A document type the business type does not need comes back as "not needed", not an error; a trade licence is kept
- [ ] An unreadable-type file comes back unsorted, not an error; format/size/corrupt errors are unchanged
- [ ] The labelled upload still works
