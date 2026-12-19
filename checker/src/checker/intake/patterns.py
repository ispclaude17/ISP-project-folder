"""Pattern-shaped values: found by code, swapped for tokens before any model call."""

import re
from dataclasses import dataclass

# Order is priority: a GSTIN contains a PAN, so GSTIN wins the overlap.
PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("gstin", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")),
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
    ("udyam", re.compile(r"\bUDYAM-[A-Z]{2}-\d{2}-\d{7}\b")),
    ("cin", re.compile(r"\b[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b")),
    ("aadhaar", re.compile(r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)")),
    ("pan", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("phone", re.compile(r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{9}(?!\d)")),
    ("date", re.compile(r"\b\d{2}[/-]\d{2}[/-]\d{4}\b")),
)
_AADHAAR = dict(PATTERNS)["aadhaar"]


@dataclass(frozen=True)
class Candidate:
    token: str
    kind: str
    value: str
    page: int
    start: int
    end: int


def mask_aadhaar(text: str) -> str:
    """A full Aadhaar number never leaves this module: only the last four digits survive."""

    def mask(match: re.Match[str]) -> str:
        return "XXXX XXXX " + re.sub(r"\D", "", match.group())[-4:]

    return _AADHAAR.sub(mask, text)


def tokenise(pages: tuple[str, ...]) -> tuple[tuple[str, ...], dict[str, Candidate]]:
    candidates: dict[str, Candidate] = {}
    by_value: dict[tuple[str, str], str] = {}
    counters: dict[str, int] = {}
    tokenised: list[str] = []
    for page_number, text in enumerate(pages, start=1):
        taken: list[tuple[int, int, str]] = []
        for kind, pattern in PATTERNS:
            for m in pattern.finditer(text):
                if all(m.end() <= s or m.start() >= e for s, e, _ in taken):
                    taken.append((m.start(), m.end(), kind))
        taken.sort()
        out: list[str] = []
        cursor = 0
        for start, end, kind in taken:
            value = text[start:end]
            key = (kind, re.sub(r"\s+", "", value))
            if key not in by_value:
                counters[kind] = counters.get(kind, 0) + 1
                token = f"[{kind.upper()}_{counters[kind]}]"
                by_value[key] = token
                candidates[token] = Candidate(token, kind, value, page_number, start, end)
            out += [text[cursor:start], by_value[key]]
            cursor = end
        out.append(text[cursor:])
        tokenised.append("".join(out))
    return tuple(tokenised), candidates


def detokenise(text: str, candidates: dict[str, Candidate]) -> str:
    for token, candidate in candidates.items():
        text = text.replace(token, candidate.value)
    return mask_aadhaar(text)
