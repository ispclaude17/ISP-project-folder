"""Print the application record for a case described in a JSON file. A demo shell over `assemble`."""

import json
import sys
from pathlib import Path
from typing import Any

from .assemble import assemble
from .models import ApplicationRecord, Declared, NotApplicable, Person, Reading


def _load(path: Path) -> tuple[Declared, tuple[Reading, ...], tuple[NotApplicable, ...]]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    d = data["declared"]
    declared = Declared(d["business_type"], d["business_name"], tuple(Person(p["name"], p["role"]) for p in d["people"]))
    readings = tuple(
        Reading(
            r["document_type"], r["file_name"], r.get("person"), r.get("business_name"), tuple(r.get("named_people", ())),
        )
        for r in data["readings"]
    )
    waivers = tuple(NotApplicable(n["requirement_id"], n["reason"]) for n in data.get("not_applicable", ()))
    return declared, readings, waivers


def render(declared: Declared, record: ApplicationRecord) -> str:
    missing = sum(1 for r in record.requirements if r.status == "missing")
    lines = [f"{declared.business_name} ({declared.business_type})", "COMPLETE" if record.complete else f"NOT COMPLETE: {missing} missing", ""]
    for r in record.requirements:
        lines.append(f"[{r.status}] {r.tag:<4} {r.label}" + (f" - {r.detail}" if r.detail else ""))
    if record.flags:
        lines += ["", "Flags (never stop a case):"] + [f"  {f.code}: {f.subject} {', '.join(f.documents)}".rstrip() for f in record.flags]
    if record.conflicts:
        lines += ["", "Conflicts (both values kept):"]
        for c in record.conflicts:
            lines += [f"  {c.field}: " + "; ".join(f"{v.document_type}={v.value!r}" for v in c.values)]
    if record.refused_declarations:
        lines += ["", "Refused not-applicable declarations:"]
        lines += [f"  {d.requirement_id} ({d.reason}): {d.code}" for d in record.refused_declarations]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        raise SystemExit("usage: python -m checker.intake.cli CASE.json")
    declared, readings, waivers = _load(Path(args[0]))
    print(render(declared, assemble(declared, readings, waivers)))


if __name__ == "__main__":
    main()
