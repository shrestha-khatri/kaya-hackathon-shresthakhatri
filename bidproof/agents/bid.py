"""Bid reader: turns a vendor proposal into structured price, scope, exclusions,
conditions, lead time and offered products - every field tied to a verified quote."""
from __future__ import annotations

import json

from ..documents import Document
from ..llm import LLM
from ..schema import (
    SCOPE_CATEGORIES,
    BidExtraction,
    Condition,
    LeadTime,
    QuotedProduct,
    ScopeItem,
    TechnicalClaim,
)
from ..verify import number_in_quote, verification_factor, verify

SYSTEM = """You are an experienced construction estimator leveling vendor bids.
You are suspicious by nature: you look for exclusions, "by others", FOB factory terms,
short price validity, escalation clauses and lead-time conditions hidden anywhere in the text,
including footnotes and terms & conditions.
Extract ONLY what the document says. For every item give the [locator] tag of its block and an
EXACT verbatim quote (copy characters exactly, 3-35 words, no ellipses). Return one JSON object."""

PROMPT = """Extract this vendor proposal.

Return JSON:
{{
 "vendor": string,
 "total_price": {{"amount": number, "currency": "USD", "locator": str, "quote": str}} | null,  // the overall quoted total / base bid
 "scope_items": [   // EVERY scope element the bid prices, includes, excludes or carries as allowance
   {{"scope_category": one of {scopes},
     "description": str,
     "status": "priced" | "included" | "excluded" | "allowance",
       // priced = has its own dollar amount; included = stated as included with no separate price;
       // excluded = not included / by others / by purchaser / FOB factory (freight) / "not in our scope"
     "amount": number|null,
     "locator": str, "quote": str}}
 ],
 "conditions": [   // commercial terms that change risk: price validity, escalation, payment terms, cancellation, lead-time conditions
   {{"type": "price_validity" | "escalation" | "payment_terms" | "lead_time_condition" | "warranty" | "other",
     "text": str, "days": int|null, "locator": str, "quote": str}}
 ],
 "lead_time": {{"min_weeks": number|null, "max_weeks": number|null,
               "basis": "ARO" | "after_submittal_approval" | "unspecified",  // ARO = after receipt of order
               "locator": str, "quote": str}} | null,
 "products": [ {{"manufacturer": str|null, "model": str|null, "description": str, "locator": str, "quote": str}} ],
 "technical_claims": [  // ratings / materials / features the bid states for the offered equipment
   {{"parameter": snake_case e.g. "short_circuit_rating","bus_material","main_bus_ampacity","enclosure","warranty_months",
     "value_text": str, "value": number|null, "unit": str|null, "locator": str, "quote": str}}
 ]
}}
If a single lead time is given (e.g. "26 weeks"), set min_weeks = max_weeks = 26.
Freight quoted "FOB factory" or "freight by others" is an excluded freight scope item.

{doc}"""


def _num(x):
    try:
        return float(str(x).replace(",", "").replace("$", "")) if x is not None else None
    except ValueError:
        return None


def parse_bid(doc: Document, llm: LLM | None = None) -> BidExtraction:
    llm = llm or LLM()
    raw = llm.json(SYSTEM, PROMPT.format(scopes=json.dumps(SCOPE_CATEGORIES), doc=doc.render()), agent="bid_reader")
    bid = BidExtraction(doc_id=doc.doc_id, vendor=str(raw.get("vendor") or doc.doc_id))

    def drop(claim, quote, reason="quote not found in source"):
        bid.dropped_claims.append({"claim": claim, "quote": quote, "reason": reason})

    tp = raw.get("total_price") or None
    if tp:
        ev = verify(doc, tp.get("locator"), tp.get("quote"))
        amt = _num(tp.get("amount"))
        if ev.verification == "failed":
            drop(f"total price {amt}", tp.get("quote"))
        elif not number_in_quote(amt, ev.quote):
            drop(f"total price {amt}", tp.get("quote"), "amount does not appear in its own quote")
        else:
            bid.total_price, bid.total_price_evidence = amt, ev
            bid.currency = tp.get("currency") or "USD"
    if bid.total_price is None:
        bid.needs_human_review.append("Total price could not be verified from the document")

    for s in raw.get("scope_items", []) or []:
        ev = verify(doc, s.get("locator"), s.get("quote"))
        if ev.verification == "failed":
            drop(s.get("description"), s.get("quote"))
            continue
        amt = _num(s.get("amount"))
        conf = 0.95 * verification_factor(ev)
        if amt is not None and not number_in_quote(amt, ev.quote):
            amt, conf = None, conf * 0.6  # keep the scope fact, drop the unproven number
        status = s.get("status") if s.get("status") in ("priced", "included", "excluded", "allowance") else "included"
        if status == "priced" and amt is None:
            status = "included"
        cat = s.get("scope_category") if s.get("scope_category") in SCOPE_CATEGORIES else "other"
        bid.scope_items.append(
            ScopeItem(scope_category=cat, description=str(s.get("description") or ""), status=status,
                      amount=amt, evidence=ev, confidence=round(conf, 2))
        )

    for c in raw.get("conditions", []) or []:
        ev = verify(doc, c.get("locator"), c.get("quote"))
        if ev.verification == "failed":
            drop(c.get("text"), c.get("quote"))
            continue
        days = c.get("days")
        try:
            days = int(days) if days is not None else None
        except (TypeError, ValueError):
            days = None
        if days is not None and not number_in_quote(days, ev.quote):
            days = None
        bid.conditions.append(Condition(type=str(c.get("type") or "other"), text=str(c.get("text") or ""),
                                        days=days, evidence=ev, confidence=round(0.95 * verification_factor(ev), 2)))

    lt = raw.get("lead_time") or None
    if lt:
        ev = verify(doc, lt.get("locator"), lt.get("quote"))
        mn, mx = _num(lt.get("min_weeks")), _num(lt.get("max_weeks"))
        if mn is None and mx is not None:
            mn = mx
        if mx is None and mn is not None:
            mx = mn
        if ev.verification == "failed" or not (number_in_quote(mn, ev.quote) and number_in_quote(mx, ev.quote)):
            drop(f"lead time {mn}-{mx} weeks", lt.get("quote"))
            bid.needs_human_review.append("Lead time could not be verified from the document")
        else:
            basis = lt.get("basis") if lt.get("basis") in ("ARO", "after_submittal_approval") else "unspecified"
            bid.lead_time = LeadTime(min_weeks=mn, max_weeks=mx, basis=basis, evidence=ev,
                                     confidence=round(0.95 * verification_factor(ev) * (0.8 if basis == "unspecified" else 1), 2))
    else:
        bid.needs_human_review.append("No lead time stated in the bid")

    for p in raw.get("products", []) or []:
        ev = verify(doc, p.get("locator"), p.get("quote"))
        if ev.verification == "failed":
            drop(p.get("description"), p.get("quote"))
            continue
        bid.products.append(QuotedProduct(manufacturer=p.get("manufacturer"), model=p.get("model"),
                                          description=str(p.get("description") or ""), evidence=ev))

    for t in raw.get("technical_claims", []) or []:
        ev = verify(doc, t.get("locator"), t.get("quote"))
        val = _num(t.get("value"))
        if ev.verification == "failed":
            drop(t.get("value_text"), t.get("quote"))
            continue
        if val is not None and not number_in_quote(val, ev.quote):
            val = None
        bid.technical_claims.append(TechnicalClaim(parameter=str(t.get("parameter") or ""), value_text=str(t.get("value_text") or ""),
                                                   value=val, unit=t.get("unit"), evidence=ev))
    return bid
