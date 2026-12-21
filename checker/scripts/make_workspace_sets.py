"""Write the fifteen made-up Workspace applications (PDFs plus a list of what to type) and the matching registry rows.

    cd checker && .venv/bin/python -m scripts.make_workspace_sets

PDFs go to checker/demo/documents/workspace/NN-name/ (git-ignored). The registry rows are printed as SQL
and appended to supabase/03-seed-registry.sql when you pass --seed.
"""

import shutil
import sys
from pathlib import Path

from tests.workspace_sets import ENTITIES, Entity, pdf_for

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "demo" / "documents" / "workspace"
SEED = ROOT / "supabase" / "03-seed-registry.sql"


def slug(e: Entity) -> str:
    return f"{e.n:02d}-" + "".join(c if c.isalnum() else "-" for c in e.name.lower()).strip("-").replace("--", "-")


def sql_rows() -> str:
    q = lambda s: "'" + s.replace("'", "''") + "'"  # noqa: E731
    pans, gstins, regs = [], [], []
    for e in ENTITIES:
        for r in e.registry():
            if r.source == "pan":
                pans.append(f"  ({q(r.key)}, {q(r.record_id)}, {q(r.name)})")
            elif r.source == "gstin":
                gstins.append(f"  ({q(r.key)}, {q(r.record_id)}, {q(r.name)}, {q(r.address or '')})")
            else:
                regs.append(f"  ({q(r.key)}, {q(r.record_id)}, {q(r.name)})")
    return (
        "-- Made-up records for the fifteen Workspace applications (checker/scripts/make_workspace_sets.py). Not real.\n"
        "-- Rana Motors is deliberately NOT here: it is the application that is not in the registry.\n"
        "insert into registry_pan (key, record_id, name) values\n" + ",\n".join(pans) + "\non conflict (key) do nothing;\n"
        "insert into registry_gstin (key, record_id, name, address) values\n" + ",\n".join(gstins) + "\non conflict (key) do nothing;\n"
        "insert into registry_registration (key, record_id, name) values\n" + ",\n".join(regs) + "\non conflict (key) do nothing;\n"
    )


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    manifest = ["# What to type for each application", ""]
    for e in ENTITIES:
        folder = OUT / slug(e)
        folder.mkdir(parents=True)
        for slot in e.slots:
            (folder / (slot.replace("|", " - ").replace(" ", "_").lower() + ".pdf")).write_bytes(pdf_for(e, slot).content)
        role = "partner" if e.kind == "partnership" else "director"
        kind = "Partnership firm" if e.kind == "partnership" else "Private limited company"
        email = "accounts@" + "".join(c for c in e.name.lower() if c.isalpha()) + ".example"
        manifest += [f"## {e.n}. {e.name}  ({e.plan})", f"- Type: {kind}", f"- Business name: {e.name}", f"- Contact email: {email}",
                     f"- {role.title()}s: " + ", ".join(e.people), f"- Folder: {slug(e)}", ""]
    (OUT / "WHAT-TO-TYPE.md").write_text("\n".join(manifest))
    rows = sql_rows()
    if "--seed" in sys.argv:
        with SEED.open("a") as f:
            f.write("\n" + rows)
    else:
        print(rows)
    print(f"Wrote {sum(1 for _ in OUT.rglob('*.pdf'))} PDFs under {OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
