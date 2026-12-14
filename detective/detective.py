#!/usr/bin/env python3
"""Borrower detective, version 1: fixed checks only (no language model).

  python3 detective/detective.py             serve the page at http://127.0.0.1:8765
  python3 detective/detective.py <borrower>  print one report and save it

A borrower is a folder in borrowers/ holding figures.csv, evidence.csv and owner_claims.csv.
Each run saves a dated markdown report in that borrower's folder.
"""
import csv
import datetime
import html
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

HERE = Path(__file__).resolve().parent
BORROWERS = HERE.parent / "borrowers"
CONFIG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")
LEVELS = ["low", "medium", "high"]
PORT = 8765


class InputError(Exception):
    pass


def read_rows(path):
    if not path.exists():
        raise InputError(f"missing input file: {path.name}")
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fixed_checks(folder):
    rows = {r["year"].strip(): r for r in read_rows(folder / "figures.csv")}
    if "last year" not in rows or "this year" not in rows:
        raise InputError("figures.csv needs 'last year' and 'this year' rows")
    try:
        s0 = float(rows["last year"]["sales"])
        s1 = float(rows["this year"]["sales"])
        r0 = float(rows["last year"]["owed_by_customers"])
        r1 = float(rows["this year"]["owed_by_customers"])
    except (KeyError, ValueError):
        raise InputError("figures.csv needs numeric 'sales' and 'owed_by_customers' columns")
    if s0 <= 0 or s1 <= 0 or r0 <= 0:
        raise InputError("'last year' sales and owed_by_customers must be positive")

    t = CONFIG["thresholds"]
    sales_growth = (s1 - s0) / s0 * 100
    rec_growth = (r1 - r0) / r0 * 100
    gap = rec_growth - sales_growth
    dso_last = r0 / s0 * 365
    dso_this = r1 / s1 * 365
    dso_rise = dso_this - dso_last

    words = [w.lower() for w in CONFIG["quarter_end_words"]]
    qe_ids = [
        r["id"] for r in read_rows(folder / "evidence.csv")
        if "quarter" in r["finding"].lower() and any(w in r["finding"].lower() for w in words)
    ]

    nc = CONFIG["next_checks"]
    return [
        {
            "id": "growth_gap",
            "fired": gap > t["receivables_growth_minus_sales_growth_points"],
            "result": f"receivables grew {rec_growth:.1f}%, sales grew {sales_growth:.1f}% (gap {gap:+.1f} points)",
            "next": nc["growth_gap"],
        },
        {
            "id": "dso_rise",
            "fired": dso_rise > t["dso_rise_days"],
            "result": f"days sales outstanding {dso_last:.1f} -> {dso_this:.1f} ({dso_rise:+.1f} days)",
            "next": nc["dso_rise"],
        },
        {
            "id": "quarter_end_spike",
            "fired": bool(qe_ids),
            "result": ("quarter-end sales spike in evidence " + ", ".join(qe_ids))
            if qe_ids else "no quarter-end sales spike in evidence",
            "next": nc["quarter_end_spike"],
        },
    ]


def claim_verdicts(folder, checks):
    # owner_claims.csv columns: id, claim, check, fires_if_true
    # fires_if_true is "yes" when the claim predicts the check fires (e.g. "customers pay late").
    fired = {c["id"]: c["fired"] for c in checks}
    out = []
    for r in read_rows(folder / "owner_claims.csv"):
        link = r["check"].strip()
        predicts_fire = r["fires_if_true"].strip().lower() == "yes"
        if link not in fired:
            verdict = "not testable by fixed checks"
        elif fired[link] == predicts_fire:
            verdict = "figures agree with this claim"
        else:
            verdict = "figures disagree with this claim"
        out.append((r["id"], r["claim"], link, verdict))
    return out


def risk_band(checks):
    n = sum(c["fired"] for c in checks)
    return LEVELS[min(n, len(LEVELS) - 1)], n


def build_report(name, now):
    folder = BORROWERS / name
    checks = fixed_checks(folder)
    verdicts = claim_verdicts(folder, checks)
    band, n = risk_band(checks)

    lines = [
        f"# Borrower report: {name}", "",
        f"Generated {now:%Y-%m-%d %H:%M}", "",
        "## 1. Risk band", "",
        f"**{band.upper()}**: {n} of {len(checks)} fixed checks fired.",
        "Thresholds are placeholders from detective/config.json. Replace them before real use.", "",
        "## 2. Fixed checks", "",
        "Explanations are not generated in this version. These are the checks.", "",
    ]
    for c in checks:
        status = "FIRED" if c["fired"] else "ok"
        lines.append(f"- **{c['id']}** ({status}): {c['result']}")

    lines += ["", "## 3. Owner's claims checked", ""]
    if verdicts:
        for cid, claim, link, verdict in verdicts:
            lines.append(f"- **{cid}** \"{claim}\" (check `{link}`): {verdict}")
    else:
        lines.append("No owner claims recorded.")

    lines += ["", "## 4. Next checks", ""]
    fired = [c for c in checks if c["fired"]]
    if fired:
        lines += [f"- {c['next']}" for c in fired]
    else:
        lines.append("No fixed check fired. Review the owner's claims manually.")
    return "\n".join(lines) + "\n"


def save_report(name, text, now):
    path = BORROWERS / name / f"report-{now:%Y%m%d-%H%M%S}.md"
    path.write_text(text, encoding="utf-8")
    return path


def run(name):
    now = datetime.datetime.now()
    text = build_report(name, now)
    return text, save_report(name, text, now)


def borrower_names():
    if not BORROWERS.exists():
        return []
    return sorted(p.name for p in BORROWERS.iterdir() if (p / "figures.csv").exists())


def page(message="", report=""):
    options = "".join(f"<li>{html.escape(n)}</li>" for n in borrower_names()) or "<li>none yet</li>"
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Borrower detective</title>
<style>
body {{ font-family: system-ui, sans-serif; max-width: 820px; margin: 2rem auto; padding: 0 1rem; }}
pre {{ background: #f5f5f5; padding: 1rem; white-space: pre-wrap; }}
.msg {{ color: #a00; }}
</style></head>
<body>
<h1>Borrower detective</h1>
<p>Type a borrower's folder name (for example <code>demo-borrower</code>) and run the check.</p>
<form method="post" action="/run">
<input name="borrower" required>
<button type="submit">Run check</button>
</form>
<p class="msg">{html.escape(message)}</p>
<pre>{html.escape(report)}</pre>
<p>Borrowers available:</p>
<ul>{options}</ul>
</body></html>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, body, status=200):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path != "/":
            self._send(page("Not found."), 404)
            return
        self._send(page())

    def do_POST(self):
        if self.path != "/run":
            self._send(page("Not found."), 404)
            return
        length = int(self.headers.get("Content-Length", 0))
        form = parse_qs(self.rfile.read(length).decode("utf-8"))
        name = form.get("borrower", [""])[0].strip()
        if not NAME_RE.match(name):
            self._send(page("Use only letters, numbers, dashes and underscores."), 400)
            return
        try:
            text, path = run(name)
        except InputError as e:
            self._send(page(f"Run stopped: {e}"), 400)
            return
        self._send(page(f"Saved {path}", text))


def main():
    if len(sys.argv) > 1:
        name = sys.argv[1]
        if not NAME_RE.match(name):
            sys.exit("Use only letters, numbers, dashes and underscores in the borrower name.")
        try:
            text, path = run(name)
        except InputError as e:
            sys.exit(f"Run stopped: {e}")
        print(text)
        print(f"Saved {path}")
        return
    server = HTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Open http://127.0.0.1:{PORT} in your browser. Press Ctrl+C to stop.")
    server.serve_forever()


if __name__ == "__main__":
    main()
