"""Award recommender (deterministic). Recommends only when the evidence is strong;
otherwise hands the decision to a person and says exactly why."""
from __future__ import annotations

from ..schema import (
    HUMAN_REVIEW_THRESHOLD,
    AwardRecommendation,
    ComplianceItem,
    DeliveryAssessment,
    LeveledBid,
    RankedBid,
)


def recommend_award(
    leveled: list[LeveledBid],
    compliance: dict[str, list[ComplianceItem]],
    delivery: dict[str, DeliveryAssessment],
) -> AwardRecommendation:
    ranking: list[RankedBid] = []
    for lb in leveled:
        issues = [
            f"{c.requirement_id} {c.parameter}: {c.status}"
            for c in compliance.get(lb.doc_id, [])
            if c.critical and c.status in ("deviates", "conflict") and not c.needs_human_review
        ]
        unsure = [
            f"{c.requirement_id} {c.parameter}: {c.status} (needs review)"
            for c in compliance.get(lb.doc_id, [])
            if c.critical and (c.needs_human_review or c.status in ("missing", "unclear"))
        ]
        d = delivery.get(lb.doc_id)
        sched = d.status if d else "unknown"
        if sched == "late":
            issues.append(f"delivery late: {d.earliest_delivery}..{d.latest_delivery} vs need-by {d.need_by}")
        ranking.append(RankedBid(vendor=lb.vendor, quoted_total=lb.quoted_total, leveled_total=lb.leveled_total,
                                 critical_issues=issues + unsure, schedule_status=sched,
                                 eligible=not issues and lb.leveled_total is not None))

    order = sorted(ranking, key=lambda r: (not r.eligible, r.leveled_total if r.leveled_total is not None else 1e18))
    reasons: list[str] = []
    cheapest_quote = min((r for r in ranking if r.quoted_total is not None), key=lambda r: r.quoted_total, default=None)
    eligible = [r for r in order if r.eligible]

    if cheapest_quote and order and cheapest_quote.vendor != order[0].vendor:
        reasons.append(
            f"{cheapest_quote.vendor} has the lowest quoted price (${cheapest_quote.quoted_total:,.0f}) but "
            + (f"is ${cheapest_quote.leveled_total:,.0f} once excluded scope is added back"
               if cheapest_quote.leveled_total is not None else "its excluded scope could not be priced")
            + (f" and has critical issues: {'; '.join(cheapest_quote.critical_issues)}" if cheapest_quote.critical_issues else "")
        )
    for r in ranking:
        if not r.eligible and r is not cheapest_quote and r.critical_issues:
            reasons.append(f"{r.vendor} not eligible: {'; '.join(r.critical_issues)}")

    if not eligible:
        reasons.append("No bid is free of critical issues - send clarification requests before award")
        return AwardRecommendation(decision="human_decision_required", recommended_vendor=None, ranking=order,
                                   reasons=reasons, confidence=0.3, needs_human_review=True)

    top = eligible[0]
    lb_top = next(l for l in leveled if l.vendor == top.vendor)
    comp_top = compliance.get(lb_top.doc_id, [])
    crit_conf = [c.confidence for c in comp_top if c.critical]
    conf = min([lb_top.confidence, 0.95, *crit_conf])
    if top.critical_issues:  # only "needs review" items remain
        conf = min(conf, 0.6)
        reasons.append(f"{top.vendor} has items that need confirmation: {'; '.join(top.critical_issues)}")
    if top.schedule_status in ("at_risk", "unknown"):
        conf = min(conf, 0.65)
        reasons.append(f"{top.vendor} delivery is {top.schedule_status}")
    if len(eligible) > 1:
        nxt = eligible[1]
        lb_next = next(l for l in leveled if l.vendor == nxt.vendor)
        gap = (nxt.leveled_total or 0) - (top.leveled_total or 0)
        overlap = (lb_top.leveled_high or top.leveled_total or 0) >= (lb_next.leveled_low or nxt.leveled_total or 0)
        if gap < 0.01 * (top.leveled_total or 1) or overlap:
            conf = min(conf, 0.6)
            reasons.append(f"{top.vendor} and {nxt.vendor} are within the leveling uncertainty (${gap:,.0f} apart)")
        else:
            reasons.append(f"{top.vendor} is ${gap:,.0f} below the next eligible bid ({nxt.vendor}) on a leveled basis")
    reasons.insert(0, f"{top.vendor}: lowest leveled cost (${top.leveled_total:,.0f}) among bids with no confirmed critical issue; delivery {top.schedule_status}")

    conf = round(conf, 2)
    decision = "recommend" if conf >= HUMAN_REVIEW_THRESHOLD else "human_decision_required"
    return AwardRecommendation(decision=decision, recommended_vendor=top.vendor, ranking=order, reasons=reasons,
                               confidence=conf, needs_human_review=decision != "recommend")
