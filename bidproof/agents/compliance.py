"""Spec compliance with a three-way cross-check: spec vs. bid vs. the manufacturer
datasheet of the product actually quoted. Catches the classic trap where the bid
letter says "complies" but the equipment it quotes cannot meet the rating."""
from __future__ import annotations

import json

from ..documents import Document
from ..llm import LLM
from ..schema import HUMAN_REVIEW_THRESHOLD, BidExtraction, ComplianceItem, Requirement
from ..verify import normalize, number_in_quote, verification_factor, verify

SYSTEM = """You are a meticulous electrical submittal reviewer for data center construction.
You check a vendor bid and the manufacturer datasheet(s) of the offered equipment against each
specification requirement. A bid letter saying "complies" is NOT proof: if the datasheet of the
quoted product shows a lower rating or different material, that is a conflict.
Only use a datasheet whose manufacturer/model matches the product quoted in this bid.
Quotes must be EXACT verbatim text with the [locator] tag and doc_id of the block. Return JSON."""

PROMPT = """REQUIREMENTS (from the specification):
{reqs}

PRODUCTS QUOTED IN THIS BID: {products}

For EACH requirement return one item:
{{"items": [
  {{"requirement_id": str,
    "status": "complies" | "deviates" | "conflict" | "missing" | "unclear",
       // complies = bid or matching datasheet explicitly meets it
       // deviates = bid/datasheet explicitly offers something that does not meet it, or takes exception
       // conflict = bid claims a compliant value but the matching datasheet shows a non-compliant one (cite BOTH)
       // missing  = neither the bid nor the matching datasheet addresses it
       // unclear  = addressed, but ambiguously
       // A service or freight listed with its own price inside the bid total IS included (complies).
    "offered": str|null,             // what is offered, in a few words
    "bid_value": number|null,        // numeric value stated in the BID, if any
    "datasheet_value": number|null,  // numeric value stated in the matching DATASHEET, if any
    "bid_quote": str|null, "bid_locator": str|null,
    "datasheet_doc_id": str|null, "datasheet_quote": str|null, "datasheet_locator": str|null,
    "explanation": str}}
]}}

{bid}

{datasheets}"""


def _meets(v: float, comparator: str | None, req: float) -> bool | None:
    if comparator == ">=":
        return v >= req - 1e-9
    if comparator == "<=":
        return v <= req + 1e-9
    if comparator == "=":
        return abs(v - req) < 1e-6
    return None


def _datasheet_matches(ds: Document, bid: BidExtraction) -> bool:
    """Record linking: the datasheet must name a model or manufacturer the bid quotes."""
    text = normalize(ds.text)
    keys = [normalize(p.model) for p in bid.products if p.model] + [
        normalize(p.manufacturer) for p in bid.products if p.manufacturer
    ]
    keys = [k for k in keys if len(k) >= 3]
    return any(k in text for k in keys) if keys else True


def check_compliance(
    requirements: list[Requirement],
    bid_doc: Document,
    bid: BidExtraction,
    datasheets: list[Document] | None = None,
    llm: LLM | None = None,
) -> list[ComplianceItem]:
    llm = llm or LLM()
    # delivery dates are judged by the delivery-risk agent, not here
    requirements = [r for r in requirements if r.category != "delivery"]
    rank = {"excluded": 4, "priced": 3, "allowance": 2, "included": 1}
    scope: dict[str, tuple] = {}
    for s in bid.scope_items:
        if s.scope_category not in scope or rank[s.status] > rank[scope[s.scope_category][0]]:
            scope[s.scope_category] = (s.status, s.evidence)
    datasheets = [d for d in (datasheets or []) if _datasheet_matches(d, bid)]
    ds_by_id = {d.doc_id: d for d in datasheets}
    reqs = [
        {k: getattr(r, k) for k in ("id", "parameter", "requirement", "comparator", "value", "unit", "critical")}
        for r in requirements
    ]
    products = [{"manufacturer": p.manufacturer, "model": p.model} for p in bid.products]
    raw = llm.json(
        SYSTEM,
        PROMPT.format(
            reqs=json.dumps(reqs, indent=1),
            products=json.dumps(products),
            bid=bid_doc.render(),
            datasheets="\n\n".join(d.render() for d in datasheets) or "(no matching datasheet provided)",
        ),
        agent="compliance_checker",
    )
    by_id = {str(i.get("requirement_id")): i for i in raw.get("items", []) or []}

    items: list[ComplianceItem] = []
    for r in requirements:
        i = by_id.get(r.id, {})
        checks: list[str] = []
        status = i.get("status") if i.get("status") in ("complies", "deviates", "conflict", "missing", "unclear") else "unclear"
        if not i:
            checks.append("model returned no assessment for this requirement")

        bid_ev = verify(bid_doc, i.get("bid_locator"), i.get("bid_quote")) if i.get("bid_quote") else None
        if bid_ev and bid_ev.verification == "failed":
            checks.append("bid quote not found in bid - discarded")
            bid_ev = None
        ds_doc = ds_by_id.get(str(i.get("datasheet_doc_id"))) or (datasheets[0] if len(datasheets) == 1 else None)
        ds_ev = verify(ds_doc, i.get("datasheet_locator"), i.get("datasheet_quote")) if (i.get("datasheet_quote") and ds_doc) else None
        if ds_ev and ds_ev.verification == "failed":
            checks.append("datasheet quote not found in datasheet - discarded")
            ds_ev = None

        def num(x, ev):
            try:
                v = float(x) if x is not None else None
            except (TypeError, ValueError):
                return None
            return v if (v is not None and ev is not None and number_in_quote(v, ev.quote)) else None

        bv, dv = num(i.get("bid_value"), bid_ev), num(i.get("datasheet_value"), ds_ev)

        # --- deterministic numeric cross-check (code overrides the model) ---------
        if r.value is not None and r.comparator in (">=", "<=", "="):
            b_ok = _meets(bv, r.comparator, r.value) if bv is not None else None
            # datasheet figures are product capabilities ("up to 5000 A"), so they can only
            # prove a conflict against a minimum/maximum requirement, not an exact one
            d_ok = _meets(dv, r.comparator, r.value) if (dv is not None and r.comparator in (">=", "<=")) else None
            if b_ok is True and d_ok is False:
                if status != "conflict":
                    checks.append(f"numeric check: bid states {bv:g} but datasheet states {dv:g} vs required {r.comparator} {r.value:g} -> conflict")
                status = "conflict"
            elif (b_ok is False or (b_ok is None and d_ok is False)) and status in ("complies", "unclear"):
                v = bv if b_ok is False else dv
                checks.append(f"numeric check: offered {v:g} fails required {r.comparator} {r.value:g} -> deviates")
                status = "deviates"
            elif b_ok is True and d_ok in (True, None) and status == "unclear":
                checks.append(f"numeric check: offered {bv:g} meets required {r.comparator} {r.value:g}")
                status = "complies"
            elif (b_ok is not None or d_ok is not None):
                checks.append("numeric check passed")

        # --- record linking: the bid's own scope lines overrule the model on scope items ---
        sc = scope.get(r.scope_category) if r.scope_category else None
        if sc and r.value is None:
            s_status, s_ev = sc
            if s_status in ("priced", "included", "allowance") and status in ("deviates", "missing", "unclear"):
                checks.append(f"bid scope line shows {r.scope_category} is {s_status} -> complies")
                status, bid_ev = "complies", s_ev
            elif s_status == "excluded" and status in ("complies", "missing", "unclear"):
                checks.append(f"bid scope line shows {r.scope_category} is excluded -> deviates")
                status, bid_ev = "deviates", s_ev

        # --- a finding must be provable --------------------------------------------
        if status in ("complies", "deviates") and not (bid_ev or ds_ev):
            checks.append(f"'{status}' had no verifiable quote -> downgraded to unclear")
            status = "unclear"
        if status == "conflict" and not (bid_ev and ds_ev):
            checks.append("conflict needs both a bid and a datasheet quote -> downgraded to unclear")
            status = "unclear"
        if (status == "conflict" and r.value is not None and bv is not None and dv is not None
                and r.comparator in (">=", "<=", "=") and _meets(bv, r.comparator, r.value)
                and (r.comparator == "=" and dv >= r.value or _meets(dv, r.comparator, r.value))):
            checks.append(f"numeric check: bid {bv:g} and datasheet {dv:g} both satisfy {r.comparator} {r.value:g} -> complies")
            status = "complies"

        base = {"complies": 0.9, "deviates": 0.9, "conflict": 0.92, "missing": 0.75, "unclear": 0.5}[status]
        vf = min([verification_factor(e) for e in (bid_ev, ds_ev) if e] or [1.0])
        conf = round(base * vf, 2)
        items.append(
            ComplianceItem(
                requirement_id=r.id, parameter=r.parameter, critical=r.critical, status=status,
                offered=i.get("offered"), bid_value=bv, datasheet_value=dv,
                spec_evidence=r.evidence, bid_evidence=bid_ev, datasheet_evidence=ds_ev,
                explanation=str(i.get("explanation") or ""), checks=checks, confidence=conf,
                needs_human_review=conf < HUMAN_REVIEW_THRESHOLD,
            )
        )
    return items
