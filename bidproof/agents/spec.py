"""Spec reader: turns a specification section into a checklist of requirements,
each one tied to a verified quote."""
from __future__ import annotations

import json
import re

from ..documents import Document
from ..llm import LLM
from ..schema import SCOPE_CATEGORIES, Requirement, SpecExtraction
from ..verify import verification_factor, verify

SYSTEM = """You are a senior construction procurement engineer reading a project specification.
Extract ONLY what the document actually says. Never infer values that are not written.
For every item give the [locator] tag of the block it came from and an EXACT verbatim quote
(copy characters exactly as written, 5-35 words, no ellipses, no paraphrase).
Return one JSON object."""

PROMPT = """Extract every procurement-relevant requirement from this specification.

Return JSON:
{{
 "package_name": string|null,
 "need_by": {{"date": "YYYY-MM-DD", "locator": str, "quote": str}} | null,   // required delivery / on-site date, if stated
 "submittal_days": {{"days": int, "locator": str, "quote": str}} | null,  // total days for submittal preparation + review before release to manufacture, if stated
 "requirements": [
   {{
     "category": one of ["electrical_rating","construction","standards_listing","features","documentation","testing","services","warranty","commercial","delivery"],
     "parameter": short snake_case name, e.g. "short_circuit_rating", "main_bus_ampacity", "bus_material", "warranty_months",
     "requirement": one-sentence plain statement of what is required,
     "comparator": ">=" | "<=" | "=" | "includes" | null,
     "value": number|null,      // numeric value if the requirement is numeric (e.g. 65 for 65 kA)
     "unit": string|null,       // e.g. "kA", "A", "V", "months", "hours", "weeks"
     "scope_category": one of {scopes} | null,   // ONLY for a separately priceable service/deliverable the supplier must provide (freight, start-up, field testing, training, spare parts); null for ratings, materials, features and warranty terms
     "critical": boolean,       // true for safety, electrical ratings, listing/standards, materials; false for docs, training, warranty, commercial
     "locator": str,
     "quote": str
   }}
 ]
}}
Keep one requirement per distinct obligation. Include services the supplier must provide
(start-up, testing, training, spare parts, freight terms, warranty).

{doc}"""


def _days(x) -> int | None:
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def extract_requirements(doc: Document, llm: LLM | None = None) -> SpecExtraction:
    llm = llm or LLM()
    raw = llm.json(SYSTEM, PROMPT.format(scopes=json.dumps(SCOPE_CATEGORIES), doc=doc.render()), agent="spec_reader")
    out = SpecExtraction(doc_id=doc.doc_id, package_name=raw.get("package_name"))

    nb = raw.get("need_by") or None
    if nb and nb.get("date") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(nb["date"])):
        ev = verify(doc, nb.get("locator"), nb.get("quote"))
        if ev.verification != "failed":
            out.need_by_date, out.need_by_evidence = nb["date"], ev
        else:
            out.dropped_claims.append({"claim": f"need_by {nb['date']}", "reason": "quote not found in source"})
    sd = raw.get("submittal_days") or None
    if sd and _days(sd.get("days")):
        ev = verify(doc, sd.get("locator"), sd.get("quote"))
        if ev.verification != "failed":
            out.submittal_days, out.submittal_evidence = _days(sd["days"]), ev

    n = 0
    for r in raw.get("requirements", []) or []:
        ev = verify(doc, r.get("locator"), r.get("quote"))
        if ev.verification == "failed":
            out.dropped_claims.append({"claim": r.get("requirement"), "reason": "quote not found in source", "quote": r.get("quote")})
            continue
        n += 1
        val = r.get("value")
        try:
            val = float(val) if val is not None else None
        except (TypeError, ValueError):
            val = None
        sc = r.get("scope_category")
        if str(r.get("category")) in ("warranty", "electrical_rating", "construction", "standards_listing", "features", "commercial"):
            sc = None if sc != "freight" else sc  # ratings/warranty terms are not separately priced scope
        out.requirements.append(
            Requirement(
                id=f"R{n:02d}",
                category=str(r.get("category") or "other"),
                parameter=str(r.get("parameter") or "requirement"),
                requirement=str(r.get("requirement") or ev.quote),
                comparator=r.get("comparator"),
                value=val,
                unit=r.get("unit"),
                scope_category=sc if sc in SCOPE_CATEGORIES else None,
                critical=bool(r.get("critical")),
                evidence=ev,
                confidence=round(0.95 * verification_factor(ev), 2),
            )
        )
    return out
