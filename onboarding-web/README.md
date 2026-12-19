# Onboarding Checker: customer and operator sites

Two small websites for the small-business onboarding checker (Group 1 ISP). Everything runs on made-up data. A person always decides; code does the checking.

| Site | For | What it does |
|---|---|---|
| `customer-site/` | The applicant | Log in, upload four documents (PDF or photo), the site reads them (PDF text, or OCR for photos), submit, follow status, receive the decision letter. |
| `operator-site/` | Bank staff (allow-listed emails only) | Case queue, evidence per case, acknowledge flags, decide and sign off. A **Rules** page where the checker suggests a rule from the exact words that differ, you preview it on past cases, approve or reject, and code applies it. |

Both sites also have: Home, How it works, Trust (tests, limits, not-financial-advice), About (team, repo, QR), and Login.

## Folder layout

```
onboarding-web/
  customer-site/        React + TypeScript + Vite + Tailwind. Reads documents in the browser.
  operator-site/        Same stack. Case queue, checks, rules.
  demo-docs/            Made-up applicants as PDFs and JPG photos, plus a READ ME. Seven sets.
  supabase/             SQL for the shared database (run in the Supabase SQL Editor).
  share/                Output folder for the single-file builds (not committed).
```

Inside each site: `src/pages/` (one file per page), `src/lib/` (checks, rules, auth, store, parsing/OCR on the customer side), `src/site.ts` (nav and site name).

## Run it

Needs Node 20+.

```bash
cd customer-site && npm install && cp .env.example .env && npm run dev     # http://localhost:5173
cd operator-site && npm install && cp .env.example .env && npm run dev     # http://localhost:5174
```

## Build a file anyone can open

Each site builds to one self-contained HTML file (double-click to open; no server).

```bash
cd customer-site && npm run build && cp dist/index.html ../share/customer-site.html
cd operator-site && npm run build && cp dist/index.html ../share/operator-site.html
```

The fonts, background video, OCR engine and Supabase load from the internet, so the page needs a connection.

## Connect the two sites (Supabase)

Without Supabase each site works alone, but a customer's application cannot reach the operator site, because the two pages are separate browser origins. With it, applications and decisions are shared.

1. Create a Supabase project. Turn **Confirm email** off (Authentication, Sign In / Providers, Email).
2. Run `supabase/01-setup.sql` in the SQL Editor.
3. In **both** `customer-site/.env` and `operator-site/.env` set `VITE_SUPABASE_URL` (project root URL, no `/rest/v1/`) and `VITE_SUPABASE_ANON_KEY` (the publishable key, never the secret key).
4. Rebuild.

`01-setup.sql` leaves the table open to anyone with the site's key, which is fine only for synthetic data. `02-staff-lock-optional.sql` makes the database itself restrict reads and decisions to your staff emails (untested against a live project; fill in the emails first).

## Who may use the operator site

Set `VITE_STAFF_EMAILS` in `operator-site/.env` (comma-separated), then rebuild. Anyone else is refused at sign-up and login. This list is applied inside the page, so it is **not** real security on its own; use `02-staff-lock-optional.sql` for database-level enforcement.

## Demo documents

`demo-docs/` has seven made-up applicants. Sets 1 and 5 are clean, 2 and 3 fail on a planted problem, 4 needs review on the name, and 6 and 7 each trigger a brand-new rule suggestion on the Rules page. Open `demo-docs/READ ME - how to use.txt`.

## Honest limits

- Photos are read with OCR in the browser, which can misread blurry photos. Accuracy on real photos is not measured. A GSTIN misread by one character is repaired using its check digit; other misreads are only caught when documents disagree.
- Rule suggestions are worked out by code from the differing words, with templated reasons. There is no live AI call.
- Cost and speed figures on the Trust page are marked "not measured" on purpose.
- The checks run against a pretend registry and made-up data. Do not use real documents. This is a research prototype and not financial advice.

## Secrets and privacy

`.env` files are git-ignored. The built HTML in `share/` embeds the Supabase URL, publishable key and staff emails, so it is also git-ignored.

## Team

Group 1 ISP: Khush Rajde, Josh Sheth, Yash Brahmbhatt, Rohan Khambhatta.
