"""Shape checks for identifiers. Sources and their confirmation level: docs/research/identifier-formats.md."""

import re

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
