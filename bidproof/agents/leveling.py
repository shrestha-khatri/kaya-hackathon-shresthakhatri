"""Bid leveling with "true cost" (deterministic - no AI).

Puts every bid on a common scope. Where a bid excludes or is silent on a scope item
that another bidder priced, it is "plugged" with what the other bidders charged
(median, with min-max range), citing the exact line in the other bid. If nobody
priced it, no number is invented: the gap is flagged for a clarification request.
"""
from __future__ import annotations

from statistics import median

from ..schema import (
    HUMAN_REVIEW_THRESHOLD,
    BidExtraction,
    LeveledBid,
    LevelingLine,
    Requirement,
)

NOT_LEVELED = {"equipment", "other"}


def scope_status(bid: BidExtraction) -> dict[str, tuple[str, float | None, object]]:
    """category -> (status, amount, evidence) for one bid. 'excluded' wins over 'included'
    when a bid says both (the exclusion is usually the fine print)."""
    rank = {"excluded": 4, "priced": 3, "allowance": 2, "included": 1}
    out: dict[str, tuple[str, float | None, object]] = {}
    for s in bid.scope_items:
        if s.scope_category in NOT_LEVELED:
            continue
        cur = out.get(s.scope_category)
        if cur is None or rank[s.status] > rank[cur[0]]:
            amt = s.amount
            if cur and cur[0] in ("priced", "allowance") and s.status in ("priced", "allowance") and cur[1] and amt:
                amt = cur[1] + amt
            out[s.scope_category] = (s.status, amt, s.evidence)
    return out


def level_bids(
    bids: list[BidExtraction],
    requirements: list[Requirement] | None = None,
    skeptic: dict[str, dict[str, dict]] | None = None,
) -> list[LeveledBid]:
    """skeptic: optional {doc_id: {"scope:<category>": verdict}} from the skeptic pass."""
    requirements = requirements or []
    skeptic = skeptic or {}
    statuses = {b.doc_id: scope_status(b) for b in bids}
    spec_required = {r.scope_category for r in requirements if r.scope_category and r.scope_category not in NOT_LEVELED}
    categories = sorted(set().union(*[set(s) for s in statuses.values()]) | spec_required) if bids else []

    results = []
    for b in bids:
        mine = statuses[b.doc_id]
        lines: list[LevelingLine] = []
        plugs = low = high = 0.0
        gaps: list[str] = []
        confs = [1.0]
        for cat in categories:
            st, amt, ev = mine.get(cat, ("silent", None, None))
            line = LevelingLine(scope_category=cat, status=st, amount=amt, evidence=ev, spec_required=cat in spec_required)
            verdict = skeptic.get(b.doc_id, {}).get(f"scope:{cat}")
            if verdict:
                line.skeptic_verdict = verdict.get("verdict")
            if st in ("excluded", "silent"):
                if verdict and verdict.get("verdict") == "refuted":
                    # the skeptic found the item IS covered -> do not penalise, ask a human
                    line.confidence = 0.45
                    line.clarification_needed = True
                    confs.append(line.confidence)
                    lines.append(line)
                    continue
                others = [
                    (o, statuses[o.doc_id][cat])
                    for o in bids
                    if o.doc_id != b.doc_id
                    and cat in statuses[o.doc_id]
                    and statuses[o.doc_id][cat][0] in ("priced", "allowance")
                    and statuses[o.doc_id][cat][1]
                ]
                if others:
                    vals = [v[1] for _, v in others]
                    line.plug_amount = round(median(vals), 2)
                    line.plug_low, line.plug_high = min(vals), max(vals)
                    line.plug_basis = "median of " + ", ".join(f"{o.vendor} ${v[1]:,.0f}" for o, v in others)
                    line.plug_evidence = [v[2] for _, v in others]
                    plugs += line.plug_amount
                    low += line.plug_low
                    high += line.plug_high
                    line.confidence = 0.85 if st == "excluded" else 0.7
                else:
                    gaps.append(cat)
                    line.confidence = 0.5
                # silent items and spec-required exclusions always deserve a vendor question
                line.clarification_needed = st == "silent" or cat in spec_required or not others
                if cat in spec_required or st == "excluded":
                    confs.append(line.confidence)
            lines.append(line)

        qt = b.total_price
        conf = round(min(confs) if qt is not None else 0.3, 2)
        results.append(
            LeveledBid(
                vendor=b.vendor, doc_id=b.doc_id, quoted_total=qt,
                plugs_total=round(plugs, 2),
                leveled_total=round(qt + plugs, 2) if qt is not None else None,
                leveled_low=round(qt + low, 2) if qt is not None else None,
                leveled_high=round(qt + high, 2) if qt is not None and not gaps else None,
                lines=lines, unpriced_gaps=gaps, confidence=conf,
            )
        )
    return results


def needs_review(lb: LeveledBid) -> bool:
    return lb.confidence < HUMAN_REVIEW_THRESHOLD or bool(lb.unpriced_gaps)
