"""Demo: read the generated Sharma Traders pack and the fault cases, then assemble. Run from `checker/`:

    .venv/bin/python -m tests.demo_pack
"""

from checker.intake import Declared, Pack, Person, UploadedFile, assemble
from checker.intake.cli import render
from tests import factory, packs
from checker.intake.demo_reader import LabelledLineModel


def describe(slot: str, outcome_status: str, detail: str) -> str:
    return f"  {slot:<28} {outcome_status:<17} {detail}"


def main() -> None:
    declared = Declared("partnership", "Sharma Traders", (Person("Asha Sharma", "partner"), Person("Ravi Sharma", "partner")))
    pack = Pack(model=LabelledLineModel())

    print("== Clean pack, file by file")
    for slot, file in packs.sharma_pack().items():
        o = pack.upload(file, slot)
        r = o.reading
        print(describe(slot, o.status, f"{len(r.fields)} fields, {sum(f.value is not None for f in r.fields)} filled" if r else ""))
    print("\n== Faults (each against the GST slot; the GST file already there is kept)")
    for name, (slot, file) in packs.faults().items():
        o = pack.upload(file, slot)
        print(describe(name, o.status, f"{o.error.code}: {o.error.message}" if o.error else ""))
    print("\n== The same GST certificate again, then a photo of it")
    print(describe("gst (same file)", pack.upload(packs.pdf_for("gst"), "gst").status, ""))
    try:
        from checker.intake.ocr import RapidOcrEngine

        photo = UploadedFile("gst.jpg", factory.make_image(packs.lines_for("gst")))
        photo_pack = Pack(model=LabelledLineModel(), ocr=RapidOcrEngine())
        o = photo_pack.upload(photo, "gst")
        r = o.reading
        print(describe("gst photo (real OCR)", o.status, f"gstin={r.field('gstin').value if r and r.field('gstin') else None}"))  # type: ignore[union-attr]
    except ImportError:
        print("  (install the 'ocr' extra to try a photo)")

    print("\n== Assembled record\n")
    print(render(declared, assemble(declared, pack.readings())))
    print("\n== A pack with the premises proof missing\n")
    short = Pack(model=LabelledLineModel())
    for slot, file in packs.sharma_pack().items():
        if slot != "premises_proof":
            short.upload(file, slot)
    print(render(declared, assemble(declared, short.readings())).split("\n\n")[0])


if __name__ == "__main__":
    main()
