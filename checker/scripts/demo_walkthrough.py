"""Drive the running demo stack the way the customer site does (no browser): sign in, start an application, upload a set, hand over.

    cd checker && .venv/bin/python -m scripts.demo_walkthrough set-1-clean [set-2-gst-name-spelling ...]

Needs `scripts.demo_stack` running and the PDFs from `scripts.make_demo_documents`.
"""

import sys
from pathlib import Path

import httpx

from scripts.local_supabase import ANON_KEY

SB, API = "http://127.0.0.1:54321", "http://localhost:8787"
DOCS = Path(__file__).resolve().parent.parent / "demo" / "documents"
SHARMA = [{"name": "Asha Sharma", "role": "partner"}, {"name": "Ravi Sharma", "role": "partner"}]
KHUSH = [{"name": "Khush Rajde", "role": "partner"}]
SLOT = {"identity_doc_-_asha_sharma": "identity_doc|Asha Sharma", "identity_doc_-_ravi_sharma": "identity_doc|Ravi Sharma", "identity_doc_-_khush_rajde": "identity_doc|Khush Rajde", "person_pan_-_khush_rajde": "person_pan|Khush Rajde",
        "person_pan_-_asha_sharma": "person_pan|Asha Sharma", "person_pan_-_ravi_sharma": "person_pan|Ravi Sharma"}


def run(folder: str, http: httpx.Client) -> None:
    token = http.post(f"{SB}/auth/v1/token?grant_type=password", json={"email": "applicant@demo.test", "password": "demo-pass-1"}, headers={"apikey": ANON_KEY}).json()["access_token"]
    auth = {"apikey": ANON_KEY, "authorization": f"Bearer {token}"}
    case = http.post(f"{SB}/rest/v1/intake_cases", headers={**auth, "prefer": "return=representation"},
                     json={"business_type": "partnership", "business_name": "Sharma Traders", "people": KHUSH if "khush" in folder else SHARMA,
                           "contact_email": "khush.rajde@demo.test" if "khush" in folder else "asha@sharmatraders.example"}).json()[0]["id"]
    print(f"\n{folder}: case started")
    for pdf in sorted((DOCS / folder).glob("*.pdf")):
        slot = SLOT.get(pdf.stem, pdf.stem)
        path = f"{case}/{slot}/{pdf.name}"
        http.post(f"{SB}/storage/v1/object/intake-files/{path}", headers=auth, files={"": (pdf.name, pdf.read_bytes(), "application/pdf")}).raise_for_status()
        out = http.post(f"{API}/api/upload", headers=auth, json={"case_id": case, "slot": slot, "file_path": path, "file_name": pdf.name}).json()
        print(f"  {slot:<34} {out.get('status')}  {(out['error'] if isinstance(out.get('error'), str) else (out.get('error') or {}).get('message', ''))}")
    done = http.post(f"{API}/api/submit", headers=auth, json={"case_id": case}).json()
    print("  hand-over:", done.get("status"), done.get("code", ""))


if __name__ == "__main__":
    with httpx.Client(timeout=120) as client:
        for name in sys.argv[1:] or ["set-1-clean"]:
            run(name, client)
