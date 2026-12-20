"""One live run against the real model on the generated Sharma Traders documents. Kept apart from the automatic tests.

    ANTHROPIC_API_KEY=... .venv/bin/python scripts/live_check.py            # real model (costs a few cents)
    .venv/bin/python -m scripts.live_check --stand-in                       # checks this script itself, no key, no cost

Reports field accuracy as it is. No target is set in advance. The key is read from the environment and never printed.
"""

import sys
from collections import Counter

from checker.intake import Pack, Reading, UploadedFile
from checker.intake.anthropic_model import AnthropicModel, ModelError
from tests import factory, packs
from checker.intake.demo_reader import LAYOUT, LabelledLineModel


def norm(text: str) -> str:
    return "".join(text.split()).lower()


def expected(slot: str) -> dict[str, list[str]]:
    doc = slot.partition("|")[0]
    printed = {line.split(":", 1)[0]: line.split(":", 1)[1].strip() for line in packs.lines_for(slot)[1:]}
    out: dict[str, list[str]] = {}
    for key, label in LAYOUT[doc][1]:
        value = printed[label]
        if key == "aadhaar_last4":
            out[key] = ["".join(c for c in value if c.isdigit())[-4:]]
        elif ";" in value:
            out[key] = [v.strip() for v in value.split(";")]
        else:
            out[key] = [value]
    return out


def score(slot: str, reading: Reading, tally: Counter[str], by_method: Counter[str], label: str) -> None:
    for key, want in expected(slot).items():
        got = [f.value for f in reading.fields if f.key == key and f.value]
        method = next((f.method for f in reading.fields if f.key == key and f.value), "none")
        tally[f"{label}: total"] += 1
        if not got:
            tally[f"{label}: empty"] += 1
        elif {norm(w) for w in want} == {norm(g) for g in got}:
            tally[f"{label}: correct"] += 1
            by_method[method] += 1
        else:
            tally[f"{label}: wrong"] += 1
            print(f"  WRONG  {slot} {key}: wanted {want}, got {got}")


def main() -> None:
    stand_in = "--stand-in" in sys.argv
    model = LabelledLineModel() if stand_in else AnthropicModel.from_env()
    tally: Counter[str] = Counter()
    by_method: Counter[str] = Counter()

    print(f"Model: {'scripted stand-in (harness check only)' if stand_in else 'real model'}")
    pack = Pack(model=model)
    for slot, file in packs.sharma_pack().items():
        outcome = pack.upload(file, slot)
        tally["PDFs: documents"] += 1
        if outcome.reading is None:
            print(f"  NOT READ {slot}: {outcome.error.code if outcome.error else outcome.status}")
            continue
        tally["PDFs: classified correctly"] += 1
        score(slot, outcome.reading, tally, by_method, "PDFs")

    try:
        from checker.intake.ocr import RapidOcrEngine

        photos = Pack(model=model, ocr=RapidOcrEngine())
        for slot in ("gst", "identity_doc|Asha Sharma"):
            photo = UploadedFile(slot.replace("|", "-").replace(" ", "_") + ".jpg", factory.make_image(packs.lines_for(slot)))
            outcome = photos.upload(photo, slot)
            tally["Photos: documents"] += 1
            if outcome.reading is None:
                print(f"  NOT READ photo {slot}: {outcome.error.code if outcome.error else outcome.status}")
                continue
            tally["Photos: classified correctly"] += 1
            score(slot, outcome.reading, tally, by_method, "Photos")
    except ImportError:
        print("  (OCR extra not installed: photos skipped)")
    except ModelError as err:
        print(f"  model error on photos: {err}")

    print("\nResult (generated, made-up documents; not a real-world benchmark):")
    for key in sorted(tally):
        print(f"  {key:<32} {tally[key]}")
    print("  correct fields by read method:", dict(by_method))


if __name__ == "__main__":
    main()
