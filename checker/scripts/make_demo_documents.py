"""Write the made-up demo documents (PDFs) to checker/demo/documents, to upload on the customer site.

    cd checker && .venv/bin/python -m scripts.make_demo_documents

Sets 1 to 3: the made-up business Sharma Traders (partnership, partners Asha Sharma and Ravi Sharma).
Sets 4 and 5: Sharma Traders with one partner, Khush Rajde (made-up PAN and Aadhaar numbers; the PAN is in the demo registry seed).

  set-1-clean               everything agrees: expect all checks verified
  set-2-gst-name-spelling   the GST certificate spells the name "SHARMA TRDRS": needs review (a rule can later accept it)
  set-3-different-address   the electricity bill shows another address: a failed address check
  set-6-address-abbreviated   a small address difference: low risk, the agent approves it
  set-7-address-incomplete    a bigger address difference: low risk, the agent asks for a document
  set-8-expired-licence       an extra trade licence that has expired: medium risk, an operator decides
  set-4-khush-rajde-clean   one partner, everything agrees
  set-5-khush-rajde-gst-spelling   one partner, GST certificate spelled "SHARMA TRDRS"

Sets 9 and 10: private limited companies (certificate of incorporation, MOA, AOA, board resolution; directors, not partners).
  set-9-jr-roadlines-clean   JR Roadlines Pvt. Ltd., directors Jayesh Rajde and Dhiren Rajde: everything agrees and the registry knows it
  set-10-shamson-tradelink-high-risk   Shamson Tradelink Pvt. Ltd., directors Khush Rajde and Jeet Rajde: not in the registry, documents disagree

Set 11: a limited liability partnership (LLP agreement, designated partners).
  set-11-patel-shah-llp-clean   Patel Shah Associates LLP, designated partners Tejas Patel and Reena Shah: everything agrees and the registry knows it
"""

import shutil
from pathlib import Path

from tests import company_packs, factory, packs

# A second made-up business owner for demos: one partner, made-up PAN and Aadhaar numbers. The PAN is in the demo registry seed.
packs.PARTNERS["Khush Rajde"] = ("ABCPR4321K", "4567 8901 2345", "10/10/1990")

OUT = Path(__file__).resolve().parent.parent / "demo" / "documents"


def sharma_slots() -> list[str]:
    return [s for s in packs.sharma_pack() if "Khush" not in s]


def khush_slots() -> list[str]:
    return [s for s in sharma_slots() if "|" not in s] + ["identity_doc|Khush Rajde", "person_pan|Khush Rajde"]


def write(folder: str, edits: dict[str, dict[str, str]], slots: list[str] | None = None, one_partner: bool = False) -> None:
    target = OUT / folder
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    for slot in slots or sharma_slots():
        lines = packs.lines_for(slot)
        if one_partner:
            lines = [line.replace("Asha Sharma; Ravi Sharma", "Khush Rajde").replace("Mahesh Sharma", "Mahesh Rajde") for line in lines]
        for old, new in edits.get(slot, {}).items():
            lines = [line.replace(old, new) for line in lines]
        (target / (slot.replace("|", " - ").replace(" ", "_").lower() + ".pdf")).write_bytes(factory.make_pdf([lines]))


def write_company(folder: str, company: company_packs.Company) -> None:
    target = OUT / folder
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    for slot in company_packs.slots_for(company):
        (target / (slot.replace("|", " - ").replace(" ", "_").lower() + ".pdf")).write_bytes(factory.make_pdf([company_packs.lines_for(company, slot)]))


def main() -> None:
    write("set-1-clean", {})
    write("set-2-gst-name-spelling", {"gst": {"SHARMA TRADERS": "SHARMA TRDRS", "Sharma Traders": "Sharma Trdrs"}})
    write("set-3-different-address", {"premises_proof": {packs.ADDRESS: "Plot 22, Navrangpura, Ahmedabad 380009"}})
    write("set-6-address-abbreviated", {"premises_proof": {packs.ADDRESS: "Shop 9, Ring Road, Srt, Gj 395002"}})
    write("set-7-address-incomplete", {"premises_proof": {packs.ADDRESS: "Shop 9, Ring Road, Srt, Gj"}})
    write("set-8-expired-licence", {"trade_licence": {"30/06/2027": "30/06/2025"}}, [*sharma_slots(), "trade_licence"])
    write("set-4-khush-rajde-clean", {}, khush_slots(), one_partner=True)
    write("set-5-khush-rajde-gst-spelling", {"gst": {"SHARMA TRADERS": "SHARMA TRDRS", "Sharma Traders": "Sharma Trdrs"}}, khush_slots(), one_partner=True)
    write_company("set-9-jr-roadlines-clean", company_packs.JR_ROADLINES)
    write_company("set-10-shamson-tradelink-high-risk", company_packs.SHAMSON_TRADELINK)
    write_company("set-11-patel-shah-llp-clean", company_packs.PATEL_SHAH_ASSOCIATES)
    print(f"Wrote {sum(1 for _ in OUT.rglob('*.pdf'))} made-up PDFs under {OUT}")


if __name__ == "__main__":
    main()
