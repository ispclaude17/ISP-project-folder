"""Grounding: a value is kept only if its quote is in the document text and the value is inside the quote."""


def _compact(text: str) -> tuple[str, list[int]]:
    chars: list[str] = []
    index: list[int] = []
    for i, ch in enumerate(text):
        if not ch.isspace():
            for piece in ch.lower():
                chars.append(piece)
                index.append(i)
    return "".join(chars), index


def locate(text: str, needle: str) -> tuple[int, int] | None:
    """Find `needle` in `text` ignoring case and all whitespace (OCR often drops spaces). Returns original span."""
    haystack, index = _compact(text)
    wanted, _ = _compact(needle)
    if not wanted:
        return None
    k = haystack.find(wanted)
    if k < 0:
        return None
    return index[k], index[k + len(wanted) - 1] + 1
