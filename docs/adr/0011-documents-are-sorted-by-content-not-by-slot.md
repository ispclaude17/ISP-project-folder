# 0011. Documents are sorted by their content, not uploaded one slot at a time

Status: accepted, 2026-12-21. Changes the labelled-upload design in the Intake spec.

## Context
The Apply page had one upload box per required document, and a file whose content contradicted its box was rejected as `WRONG_DOCUMENT`. Applicants hold a pile of papers and should not need to know which box each belongs to. The model already classifies every file's content.

## Decision
- The applicant still **declares** the business type, name and people (Declared stays their own words). They then drop all files together.
- The **sorter** reads each file and places it in the slot its content says. A document of a person is attached to the declared person whose normalised name matches exactly. A close but not exact name goes to **Unsorted** with that person pre-selected for one click, never attached silently, because name differences are what Verification judges.
- A file the sorter cannot classify, or cannot match to a person, goes to **Unsorted**. A document type not needed for the business type is listed as "not needed" and left out, except the supporting documents the catalog already accepts (such as a trade licence). None of these is an error.
- Two files of one type: the latest replaces the earlier (earlier kept in history), as before. Documents of a person repeat per person. A PDF holding several documents is rejected with a clear message.
- For an Unsorted file the applicant picks a type or person by hand. The file is read under that type. If the model says it is another type, or cannot tell what it is, it is `WRONG_DOCUMENT`: a label never turns an unreadable file into a met requirement. Picking only helps when the AI recognised the file but could not place it (a person to choose, or a close name).
- The per-slot upload boxes stay below the drop zone as a fallback.
- Applicants see what each file was understood to be (editable), plus the missing list. They never see Verification results.

## Consequences
- `WRONG_DOCUMENT` changes meaning (the applicant's own pick was contradicted), and its tests change.
- In keyless mode the stand-in reader sorts only our layout; anything else is Unsorted. Behaviour with a real model is unchanged in kind.
- Splitting combined PDFs is deliberately left for later.
