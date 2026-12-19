# Indian business identifier formats, for code checks in the onboarding checker

Researched: 2026-12-19. Facts only. Made-up data only in the project; no real identifiers are used below.

Status key: CONFIRMED = an official source states it. PARTLY = only secondary sources (or official examples, not a definition). UNCONFIRMED = no source found.

Access note: several official sites (incometaxindia.gov.in, mca.gov.in PDFs) returned HTTP 403 to automated fetching, so I could not read them directly. Where a search snippet from an official page is the only evidence, that is stated. I did not try to get around the blocking.

## Summary

| # | Item | Status |
|---|---|---|
| 1a | PAN 10-character structure, 4th and 5th character | PARTLY (Protean page read; ITD pages blocked) |
| 2a | GSTIN 4-part structure (state, PAN, entity code, checksum) | CONFIRMED (GST Rule 3(1), CBIC) |
| 2b | GSTIN 14th character is "Z" | PARTLY |
| 2c | GSTIN check-character algorithm | PARTLY |
| 2d | GST state/UT code list | CONFIRMED (GSTN e-invoice master codes) |
| 3 | CIN 21-character structure and company-type letters | PARTLY / UNCONFIRMED for the letter list |
| 4 | Udyam number format | CONFIRMED for the pattern; segment meanings UNCONFIRMED |
| 5 | LLPIN format | PARTLY |
| 6 | Public lookup API or registry | See section 6 |

## 1. PAN (Permanent Account Number) - PARTLY

Structure (source: Protean eGov Technologies, the Income Tax Department's authorised PAN service provider, successor to NSDL's PAN business): https://www.proteantech.in/articles/pan-card-number-10-characters-meaning
- Characters 1-3: letters, running series AAA to ZZZ.
- Character 4: holder status (table below).
- Character 5: first letter of the surname (individuals) or of the entity's name (non-individuals).
- Characters 6-9: digits 0001 to 9999.
- Character 10: alphabetic check character, computed from the first nine.

| 4th char | Holder type (Protean page) |
|---|---|
| P | Individual |
| C | Company |
| H | HUF |
| F | Firm / LLP |
| A | Association of Persons |
| T | Trust |
| B | Body of Individuals |
| L | Local Authority |
| J | Artificial Juridical Person |
| G | Government |

Why only PARTLY: Protean is a service provider of the Income Tax Department, not the Department's own page. The Department's own pages ("How PAN is formed", the PAN FAQ, https://www.incometaxindia.gov.in/w/how-pan-is-formed-and-how-it-gets-its-unique-identity- and https://www.incometaxindia.gov.in/documents/d/guest/faqs-on-permanent-account-number) came back 403 when fetched. A search summary of the FAQ agreed with the Protean table (A, B, C, F, G, H, J, L, P, T) but its text was partly garbled in the snippet, so I did not treat it as a read.
Not found: the algorithm for PAN's 10th (check) character. Protean says only that a formula is applied; no source I reached publishes it. UNCONFIRMED. A project check should therefore test shape only: `^[A-Z]{3}[ABCFGHJLPT][A-Z][0-9]{4}[A-Z]$`.
Tried: incometaxindia.gov.in (403 via fetch and curl), tinpan.proteantech.in verification overview (no format given).

## 2. GSTIN

### 2a. Structure - CONFIRMED
GST Registration Rules, Rule 3(1), on CBIC's site: https://cbic-gst.gov.in/gst-registration-rules.html. A GSTIN has:
- two characters for the State code;
- ten characters for the PAN (or TAN);
- two characters for the entity code;
- one checksum character.
Total 15.

### 2b. The 14th character is "Z" - PARTLY
The Rule text above says nothing about "Z". The python-stdnum library (open-source, secondary) enforces 14th character = "Z" and 13th character not "0", and describes the 13th as an alphanumeric registration count for the same PAN in that state: https://sources.debian.org/data/main/p/python-stdnum/2.2-1/stdnum/in_/gstin.py. Treat "Z" as the current convention, not a published rule; a tolerant check could warn rather than reject.

### 2c. Check-character algorithm - PARTLY
No GSTN or CBIC document describing it was found (searched gst.gov.in, cbic-gst.gov.in; the CGST Act and Rules text only say "checksum character"). The method below comes from python-stdnum (same URL), which names it "Luhn mod 36" over the alphabet `0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ`. One secondary page gave different weights (1,3,...); the stdnum method reproduced its own published example, so I used it.

Algorithm (computes the 15th character from the first 14):
1. Map each character to a value 0-35 using the alphabet above.
2. Multiply by a weight: 1 for odd positions (1st, 3rd, ...), 2 for even positions (2nd, 4th, ...).
3. For each product p, add `p // 36 + p % 36` to a running total.
4. Check character = alphabet[(36 - total % 36) % 36].

Worked examples (computed by me with a short script, checked against the library example):
- Library docstring example `27AAPFU0939F1ZV` (python-stdnum docs, not an official document): first 14 characters `27AAPFU0939F1Z`, total 221, 221 mod 36 = 5, 36 - 5 = 31, which is "V". Matches.
- Made-up number: `27ABCDE1234F1Z`, total 180, 180 mod 36 = 0, check = "0". Full value `27ABCDE1234F1Z0`.
- Made-up number: `29AAAAA0000A1Z`, total 146, 146 mod 36 = 2, 36 - 2 = 34, which is "Y". Full value `29AAAAA0000A1ZY`.
The made-up values are for tests only; the PANs in them are not claimed to be valid PANs.

### 2d. State/UT codes - CONFIRMED
Source: GSTN e-invoice master codes, https://einvoice1.gst.gov.in/Others/MasterCodes (read directly).

| Code | State/UT | Code | State/UT |
|---|---|---|---|
| 01 | Jammu and Kashmir | 21 | Odisha |
| 02 | Himachal Pradesh | 22 | Chhattisgarh |
| 03 | Punjab | 23 | Madhya Pradesh |
| 04 | Chandigarh | 24 | Gujarat |
| 05 | Uttarakhand | 25 | Daman and Diu |
| 06 | Haryana | 26 | Dadra and Nagar Haveli |
| 07 | Delhi | 27 | Maharashtra |
| 08 | Rajasthan | 29 | Karnataka |
| 09 | Uttar Pradesh | 30 | Goa |
| 10 | Bihar | 31 | Lakshadweep |
| 11 | Sikkim | 32 | Kerala |
| 12 | Arunachal Pradesh | 33 | Tamil Nadu |
| 13 | Nagaland | 34 | Puducherry |
| 14 | Manipur | 35 | Andaman and Nicobar |
| 15 | Mizoram | 36 | Telangana |
| 16 | Tripura | 37 | Andhra Pradesh |
| 17 | Meghalaya | 38 | Ladakh |
| 18 | Assam | 96 | Other Countries |
| 19 | West Bengal | 97 | Other Territory |
| 20 | Jharkhand | 99 | Other Countries |
Code 28 is absent from this table (the page gives no reason; it was Andhra Pradesh before Telangana was split, as I recall, not from a source). The page lists 25 and 26 separately although the two UTs merged (not stated on this page). Whether a GSTIN can still begin 28, 25 or 26 is UNCONFIRMED; a checker should accept the list above and flag others for human review rather than reject.

## 3. CIN (Corporate Identification Number) - PARTLY

What I could establish:
- A CIN is 21 characters, issued by the Registrar of Companies under the MCA (secondary summary of MCA pages; the MCA instruction-kit PDFs returned 403).
- Official MCA documents show CINs as examples, for instance the MCA's Section 25 company list shows `U80100AP1992NPL014292`: https://www.mca.gov.in/LLP/dca/RegulatoryRep/pdf/Section25_Companies.pdf (seen as a search result title only; not opened). That document gives the shape but does not define the parts.
- An MCA incorporation instruction kit states that the first selected NIC (industry) code goes into the CIN (search snippet).

Layout (read from examples; the definition itself is not from an official source, so PARTLY): 1 letter listing status (L listed, U unlisted), 5 digits industry (NIC) code, 2 letters state/UT code, 4 digits year of incorporation, 3 letters ownership/company type, 6 digits registration number. 1+5+2+4+3+6 = 21. Secondary description: https://en.wikipedia.org/wiki/Corporate_Identification_Number.
Regex consistent with that layout: `^[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}$`.

Company-type letters: UNCONFIRMED from an official source. Seen in examples: PLC (public limited), PTC (private limited), NPL (in the official Section 25 list above; reads as a not-for-profit licensed company, my inference). Other codes I recall (OPC, FTC, GOI, ULT, SGC, GAP, GAT) were not found in any source and are not to be used. Tried: mca.gov.in FAQs and instruction kits (403), searches on mca.gov.in, sebi.gov.in, rbi.org.in.
The state part of a CIN uses 2-letter codes (DL, MH, AP, UP), not the GST numeric codes. The official list of those codes was not found.

## 4. Udyam registration number - CONFIRMED (pattern only)

Official portal login page, read directly: "Enter your 19 digit Udyam Registration Number (i.e. UDYAM-XX-00-0000000)": https://www.udyamregistration.gov.in/Udyam_Login.aspx
So: the word UDYAM, hyphen, 2 characters, hyphen, 2 digits, hyphen, 7 digits. 19 characters including hyphens (the portal says "19 digit" and counts hyphens; 5+1+2+1+2+1+7 = 19). Regex: `^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$`.
The XX = letters is inferred from the placeholder and consistent with secondary sources, which say state code; the meaning of the "00" block (district? sequence?) is UNCONFIRMED. I did not find an official statement of what XX or 00 encode. Old Udyog Aadhaar numbers (12 digits) are a different format.
Tried: udyamregistration.gov.in verify page (no format text), DC-MSME bulletins (not opened).

## 5. LLPIN - PARTLY

MCA pages confirm the identifier exists and is required on LLP forms (Form 8, Form 11 instruction kits, "valid LLPIN/FLLPIN"; foreign LLPs have FLLPIN), but none of the MCA pages I reached states its character format. Secondary sources (Razorpay, IndiaFilings, others) agree: 3 letters, hyphen, 4 digits, such as `AAA-1234`, 7 characters without the hyphen being 3+4. One outlier source says 10 characters. An LLP has an LLPIN, not a CIN. Candidate regex: `^[A-Z]{3}-[0-9]{4}$`. Official-source status: UNCONFIRMED for the pattern. Tried: mca.gov.in forms and instruction kits via search.

## 6. Lookup APIs and open registries (yes/no only)

- PAN: Yes, but restricted. Bulk and API PAN verification exist only for approved external agencies registered with the Income Tax Department (DGIT Systems approval), and via Protean for eligible entities. Individuals can use the "Know your PAN" / "Verify your PAN" pages on incometax.gov.in. Not open to a college project.
- GSTIN: Public no-login "Search Taxpayer" web page exists on gst.gov.in (with captcha). Programmatic access is through GST Suvidha Providers (GSP) and the GST developer portal, not open.
- CIN / LLPIN: MCA "View Company/LLP Master Data" lookup by name or number exists on mca.gov.in. data.gov.in also lists a "Company Master Data" dataset (MCA, NDSAP licence, last updated dates vary across mirrors). No open API verified.
- Udyam: A public "Verify Udyam Registration" page exists on udyamregistration.gov.in; no open API found.
The project uses a pretend registry, so none of these are needed.

## Things not confirmed from an official source
- PAN 4th-character table (Income Tax Department page blocked; Protean used).
- PAN check-character algorithm.
- GSTIN "Z" rule and the check-character algorithm.
- Whether GST codes 25, 26, 28 can appear in current GSTINs.
- CIN layout definition and company-type letter list; CIN state code list.
- Udyam segment meanings.
- LLPIN format.
