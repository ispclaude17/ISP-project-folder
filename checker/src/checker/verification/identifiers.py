"""Shape checks for identifiers. Sources and their confirmation level: docs/research/identifier-formats.md."""

import re
from datetime import date, datetime

_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
# GSTN e-invoice master codes (confirmed). 28 is absent from that list, so it is rejected.
GST_STATES = frozenset({f"{n:02d}" for n in range(1, 39) if n != 28} | {"96", "97"})
_PAN = re.compile(r"[A-Z]{3}[ABCFGHJLPT][A-Z][0-9]{4}[A-Z]")  # shape only: the last character's rule is unconfirmed
_GSTIN = re.compile(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]")


def pan_shape_ok(pan: str) -> bool:
    return _PAN.fullmatch(pan) is not None


def gstin_check_char(first14: str) -> str:
    """Luhn mod 36 (secondary source only, see the research file; reproduces a published example)."""
    total = 0
    for i, char in enumerate(first14):
        product = _ALPHABET.index(char) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return _ALPHABET[(36 - total % 36) % 36]


def gstin_problem(gstin: str) -> str | None:
    """None when the GSTIN is well formed, else a plain reason (never the value itself)."""
    if len(gstin) != 15 or _GSTIN.fullmatch(gstin) is None:
        return "The GSTIN does not have the 15-character shape."
    if gstin[:2] not in GST_STATES:
        return "The state code is not in the list of GST state codes."
    if gstin_check_char(gstin[:14]) != gstin[14]:
        return "The last character does not match the calculated check character."
    return None

_UDYAM = re.compile(r"UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}")  # pattern from the official portal's login page
_CIN = re.compile(r"[LU][0-9]{5}[A-Z]{2}[0-9]{4}[A-Z]{3}[0-9]{6}")  # layout from examples only (partly confirmed)

STATE_NAMES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand", "06": "Haryana",
    "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland",
    "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal", "20": "Jharkhand",
    "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat", "25": "Daman and Diu", "26": "Dadra and Nagar Haveli",
    "27": "Maharashtra", "29": "Karnataka", "30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
    "35": "Andaman and Nicobar", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
}
# the PAN holder letter that fits each business type (letter table: secondary source only)
HOLDER_LETTERS = {"proprietorship": "P", "partnership": "F", "llp": "F", "private_limited": "C", "opc": "C"}


def problem(validator: str, value: str) -> str | None:
    """None when the value is well formed, else a plain reason (never the value itself)."""
    if validator == "pan":
        return None if pan_shape_ok(value) else "The PAN does not have the right shape."
    if validator == "gstin":
        return gstin_problem(value)
    if validator == "udyam":
        return None if _UDYAM.fullmatch(value) else "The Udyam number does not match UDYAM-XX-00-0000000."
    if validator == "cin":
        return None if _CIN.fullmatch(value) else "The CIN does not have the 21-character layout."
    raise ValueError(validator)


def states_in(text: str) -> set[str]:
    """GST state codes whose names appear in the text."""
    low = text.lower()
    return {code for code, name in STATE_NAMES.items() if name.lower() in low}


def parse_date(text: str) -> date | None:
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    return None
