# 0004. OCR is in scope; run on Vercel, with a container fallback

Status: accepted, 2026-12-19. Supersedes "text-based PDFs only; OCR out of scope" in the plan.

## Context
Photos and scans are common for small-business documents. The site is hosted on Vercel.

## Decision
- Accept PDF, JPG and PNG. Any other format returns `FORMAT_UNSUPPORTED` and lists the supported formats. English only in v1.
- OCR runs locally in the Python agent with a pip-installable library (for example RapidOCR with onnxruntime), so no document goes to a second vendor. The same text pipeline feeds the model, so grounding works the same way.
- Limits: 10 MB per file, 20 pages per document, 30 uploads per case per hour (setting `INTAKE_UPLOADS_PER_HOUR`; raised from 10 because a two-partner partnership needs 11 uploads before any retry; owner to confirm), a daily cap on model calls, sign-in required. Virus scanning is a known gap.
- First ticket is a spike that installs the OCR library and PDF reader on Vercel and runs one photo through. If the bundle is too large or too slow, the agent moves to a container host with Tesseract. The Python code does not change.

## Consequences
Vercel Python limits (bundle size, run time) were read from search summaries and must be checked against the live docs in the spike. Record the spike result here.

## Spike result (partial, 2026-12-19, ticket 01)

Measured, not yet deployed: the Vercel CLI is not installed and not signed in here, so nothing was run on Vercel itself.

- **Install size, Linux x86_64 wheels, Python 3.12, uncompressed:** RapidOCR (onnxruntime) with pypdf and pypdfium2: **486 MB** with the default `opencv-python`; **371 MB** using `opencv-python-headless` and installing RapidOCR with `--no-deps`. Biggest parts: OpenCV 176 MB, onnxruntime 75 MB, numpy 55 MB, RapidOCR with its models 17 MB.
- **Against Vercel's limit:** Vercel's changelog says the Python limit is 500 MB uncompressed (read from search summaries, check the live docs). The lean build leaves about 129 MB for the Claude client, the Supabase client and our code. It fits on paper but is tight, and a Hobby account may not get the larger "Large Functions" limit.
- **Speed on a Mac (indicative only):** engine load 6.8 s, then 0.4 s per photo. On Vercel the engine load would be a cold-start cost per instance.
- **OCR quality finding (affects ticket 02):** on a generated certificate the engine dropped the heading line entirely and lost the spaces between uppercase words ("LegalName:SHARMATRADERS"). So grounding must compare quotes against document text ignoring whitespace, and classification cannot rely on finding a printed title.

**Still to do:** deploy a one-endpoint function with the lean install to Vercel, confirm it builds and answers within the run-time limit. If the build fails or the cold start is too slow, move the agent to a container host with Tesseract, as decided above.
