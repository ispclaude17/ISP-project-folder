# Demo documents

All businesses and numbers are made up. Each folder holds the four documents a customer uploads (PDF), plus `as photos (JPG)` with the same four as photos to try the OCR path.

## How to use
1. Open the customer site and log in.
2. Pick ONE set. Upload its four files, one per step: application form, PAN card, GST certificate, trade licence.
3. Nothing needs typing. The site reads each document and shows what it found.
4. Submit, then open the operator site to review the case.

## What each set does

| Folder | Business | Expected result |
|---|---|---|
| `set-1-clean` | Singh Logistics Pvt Ltd | All checks verified |
| `set-2-expired-licence` | Kaveri Textiles LLP | Failed: licence expired. The letter asks for a current licence |
| `set-3-different-address` | Anand Spices & Co | Failed: addresses differ. The letter asks for proof of address |
| `set-4-name-spelling` | Shri Balaji Traders vs Shree Balaji Traders | Needs review on the name. Good for the Rules page (existing suggestion "shri" to "shree") |
| `set-5-clean-second` | Bhavani Agro Industries Pvt Ltd | All checks verified |
| `set-6-new-rule-abbreviation` | Mohd Yusuf Traders vs Mohammad Yusuf Traders | Needs review. Rules page suggests a new rule: "mohd" to "mohammad" |
| `set-7-new-rule-spelling` | Gaikwad Transport vs Gaekwad Transport | Needs review. Rules page suggests a new rule: "gaikwad" to "gaekwad" |

## To see a new rule appear
Submit set 6 or 7 on the customer site, then open the operator site, Rules. The suggestion is worked out from the exact words that differ, so it only appears once a case like this arrives. Open it, read the preview, write a reason and approve. Then open the case in the Workspace: the name check now verifies. Use Replay to see exactly what moved.

## Tips
- Photos work best when the text is sharp. If a photo is rejected as unreadable, use the PDF.
- The first photo you upload takes longer while the reader downloads (needs internet).
