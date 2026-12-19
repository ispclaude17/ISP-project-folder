"""Normalise and compare names and addresses. Similarity is deterministic and comes from code, never a model."""

import re
from difflib import SequenceMatcher

_WORDS = {
    "pvt": "private", "ltd": "limited", "co": "company", "corp": "corporation", "rd": "road", "st": "street",
    "ave": "avenue", "opp": "opposite", "nr": "near", "bldg": "building", "apt": "apartment", "no": "number",
}


def normalise(text: str) -> str:
    lowered = re.sub(r"\bm\s*/\s*s\b", " ", text.lower()).replace("&", " and ")
    tokens = re.sub(r"[^a-z0-9 ]+", " ", lowered).split()
    return " ".join(_WORDS.get(t, t) for t in tokens)


def similarity(a: str, b: str) -> float:
    """1.0 when the normalised texts hold the same words, whatever their order."""
    ta, tb = " ".join(sorted(normalise(a).split())), " ".join(sorted(normalise(b).split()))
    if not ta and not tb:
        return 1.0
    return round(SequenceMatcher(None, ta, tb).ratio(), 4)


def status_for(score: float, verified_at: float, review_at: float) -> str:
    return "verified" if score >= verified_at else "needs_review" if score >= review_at else "mismatch"
