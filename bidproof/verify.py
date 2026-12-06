"""Proof-carrying answers: deterministic checks that a model's citation is real.

The model must return a verbatim quote plus the locator it came from. This module
(no AI involved) confirms the quote exists in the source document. Claims whose
quote cannot be found are never shown as facts.
"""
from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

from .documents import Document
from .schema import Evidence

_TRANS = str.maketrans(
    {
        "‘": "'", "’": "'", "“": '"', "”": '"',
        "–": "-", "—": "-", "−": "-", " ": " ",
        "•": " ", "·": " ",
    }
)


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").translate(_TRANS).lower()
    s = re.sub(r"-\s*\n\s*", "", s)  # de-hyphenate line breaks
    s = re.sub(r"[\s|]+", " ", s)
    return s.strip(" .;:,")


FUZZY_THRESHOLD = 90


def verify(doc: Document | None, locator: str | None, quote: str | None) -> Evidence:
    """Return an Evidence object with its verification status filled in."""
    # models sometimes wrap the quote in quote marks or append the locator tag ("... [p.1]")
    quote = re.sub(r"\s*\[[^\]]{1,20}\]\s*$", "", (quote or "").strip()).strip().strip('"\'')
    ev = Evidence(doc_id=doc.doc_id if doc else "?", locator=(locator or "").strip("[] "), quote=quote)
    q = normalize(quote)
    if doc is None or len(q) < 3:
        ev.verification = "failed"
        return ev

    seg = doc.segment(ev.locator)
    if seg and q in normalize(seg.text):
        ev.verification, ev.match_score = "exact", 1.0
        return ev
    for s in doc.segments:  # right quote, wrong locator -> fix the locator
        if q in normalize(s.text):
            ev.locator, ev.verification, ev.match_score = s.locator, "relocated", 1.0
            return ev
    best, best_loc = 0.0, ev.locator
    for s in doc.segments:
        score = fuzz.partial_ratio(q, normalize(s.text))
        if score > best:
            best, best_loc = score, s.locator
    if best >= FUZZY_THRESHOLD:
        ev.locator, ev.verification, ev.match_score = best_loc, "fuzzy", round(best / 100, 3)
    else:
        ev.verification, ev.match_score = "failed", round(best / 100, 3)
    return ev


def verification_factor(ev: Evidence | None) -> float:
    if ev is None:
        return 0.0
    return {"exact": 1.0, "relocated": 0.95, "fuzzy": 0.8}.get(ev.verification, 0.0)


_NUM = re.compile(r"\d[\d,]*\.?\d*")


def number_in_quote(value: float | None, quote: str) -> bool:
    """True if a numeric value the model reported actually appears in its quote."""
    if value is None:
        return True
    for tok in _NUM.findall(quote or ""):
        try:
            n = float(tok.replace(",", ""))
        except ValueError:
            continue
        if abs(n - value) < 0.01 or (value >= 1000 and abs(n * 1000 - value) < 1):  # "$412.5k"
            return True
    return False
