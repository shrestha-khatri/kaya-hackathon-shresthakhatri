"""Delivery risk (deterministic): does each bid's quoted lead time land before the
need-by date? Uses the vendor's own range; never invents a tighter one. Every
assumption (award date, submittal cycle) is written out so a PM can challenge it."""
from __future__ import annotations

from datetime import date, timedelta

from ..schema import HUMAN_REVIEW_THRESHOLD, BidExtraction, DeliveryAssessment, Evidence

DEFAULT_SUBMITTAL_DAYS = 28  # used only when the spec does not say; flagged as an assumption


def assess_delivery(
    bid: BidExtraction,
    need_by: str | None,
    award_date: str | None = None,
    submittal_days: int | None = None,
    need_by_evidence: Evidence | None = None,
    submittal_evidence: Evidence | None = None,
) -> DeliveryAssessment:
    award = date.fromisoformat(award_date) if award_date else date.today()
    assumptions = [f"Purchase order issued on {award.isoformat()}" + ("" if award_date else " (today; pass award_date to change)")]
    evidence: list[Evidence] = [e for e in (need_by_evidence,) if e]
    lt = bid.lead_time
    conf = lt.confidence if lt.evidence else 0.0

    if lt.min_weeks is None or lt.evidence is None:
        return DeliveryAssessment(vendor=bid.vendor, need_by=need_by, award_date=award.isoformat(), earliest_delivery=None,
                                  latest_delivery=None, float_days_best=None, float_days_worst=None, status="unknown",
                                  assumptions=assumptions + ["No verifiable lead time in the bid"], evidence=evidence,
                                  confidence=0.0, needs_human_review=True)
    evidence.append(lt.evidence)

    start = award
    if lt.basis == "after_submittal_approval":
        if submittal_days:
            assumptions.append(f"Lead time starts after submittal approval: +{submittal_days} days per spec")
            if submittal_evidence:
                evidence.append(submittal_evidence)
        else:
            submittal_days = DEFAULT_SUBMITTAL_DAYS
            assumptions.append(f"Lead time starts after submittal approval; spec gives no cycle, assumed {submittal_days} days")
            conf *= 0.8
        start = award + timedelta(days=submittal_days)
    elif lt.basis == "unspecified":
        assumptions.append("Bid does not say when the lead time starts (ARO vs. after approval) - treated as ARO")

    lt_conditions = [c for c in bid.conditions if c.type == "lead_time_condition"]
    for c in lt_conditions:
        assumptions.append(f"Vendor condition on lead time: \"{c.evidence.quote}\"")
        evidence.append(c.evidence)
        conf *= 0.9

    earliest = start + timedelta(weeks=lt.min_weeks)
    latest = start + timedelta(weeks=lt.max_weeks or lt.min_weeks)
    if lt.min_weeks == lt.max_weeks:
        assumptions.append("Vendor quoted a single lead time, not a range - real-world slip is not modelled")

    if not need_by:
        status, fb, fw = "unknown", None, None
        assumptions.append("No need-by date given or found in the spec")
        conf = 0.0
    else:
        nb = date.fromisoformat(need_by)
        fb, fw = (nb - earliest).days, (nb - latest).days
        status = "on_time" if fw >= 0 else ("at_risk" if fb >= 0 else "late")
        if status == "on_time" and fw < 14:
            status = "at_risk"
            assumptions.append("Less than 2 weeks of float at the late end of the range")

    conf = round(conf, 2)
    return DeliveryAssessment(
        vendor=bid.vendor, need_by=need_by, award_date=award.isoformat(),
        earliest_delivery=earliest.isoformat(), latest_delivery=latest.isoformat(),
        float_days_best=fb, float_days_worst=fw, status=status, assumptions=assumptions,
        evidence=evidence, confidence=conf, needs_human_review=conf < HUMAN_REVIEW_THRESHOLD or status == "unknown",
    )
