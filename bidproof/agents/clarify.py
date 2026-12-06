"""Clarification drafter (deterministic templates - no AI, so nothing can be made up).

Turns every gap, conflict and uncertainty into a question the buyer can send to the
vendor tomorrow. Drafts are never sent: status is always draft_awaiting_approval.
"""
from __future__ import annotations

from ..schema import (
    BidExtraction,
    ClarificationDraft,
    ClarificationItem,
    ComplianceItem,
    DeliveryAssessment,
    LeveledBid,
    Requirement,
)

LABEL = {
    "freight": "freight to jobsite",
    "offloading_rigging": "offloading / rigging",
    "startup_commissioning": "manufacturer start-up and commissioning",
    "field_testing": "field acceptance testing",
    "factory_testing": "factory witness testing",
    "training": "owner training",
    "spare_parts": "spare parts",
    "extended_warranty": "extended warranty",
    "submittals_drawings": "submittal drawings",
    "taxes": "sales tax",
    "bonds_insurance": "bonds / insurance",
    "installation": "installation",
}


def _cite(ev) -> str:
    return f'{ev.doc_id} {ev.locator}: "{ev.quote}"' if ev else ""


def draft_clarifications(
    bid: BidExtraction,
    compliance: list[ComplianceItem],
    leveled: LeveledBid | None,
    delivery: DeliveryAssessment | None,
    requirements: list[Requirement],
    package: str = "the package",
    min_price_validity_days: int = 30,
) -> ClarificationDraft | None:
    reqs = {r.id: r for r in requirements}
    items: list[ClarificationItem] = []
    scope_lines = {l.scope_category: l for l in (leveled.lines if leveled else []) if l.clarification_needed}

    for c in compliance:
        r = reqs.get(c.requirement_id)
        if r and r.scope_category in scope_lines and c.status in ("deviates", "missing", "unclear"):
            continue  # asked once, below, as a priced scope question
        spec = f"Spec {r.evidence.doc_id} {r.evidence.locator} requires: \"{r.evidence.quote}\"" if r else ""
        if c.status == "conflict":
            items.append(ClarificationItem(
                ref=c.requirement_id,
                question=(f"Your proposal states \"{c.bid_evidence.quote}\", but the manufacturer datasheet for the quoted "
                          f"equipment states \"{c.datasheet_evidence.quote}\". {spec}. Please confirm the rating of the "
                          f"equipment you are offering and provide certified test data."),
                evidence=[e for e in (c.bid_evidence, c.datasheet_evidence, c.spec_evidence) if e]))
        elif c.status == "deviates":
            items.append(ClarificationItem(
                ref=c.requirement_id,
                question=(f"Your proposal offers {c.offered or 'an alternative'} ({_cite(c.bid_evidence or c.datasheet_evidence)}). "
                          f"{spec}. Please confirm whether you can provide a compliant product and any price/lead-time impact."),
                evidence=[e for e in (c.bid_evidence, c.datasheet_evidence, c.spec_evidence) if e]))
        elif c.status in ("missing", "unclear") and (c.critical or c.needs_human_review):
            items.append(ClarificationItem(
                ref=c.requirement_id,
                question=f"{spec}. Your proposal does not clearly address this. Please confirm compliance in writing.",
                evidence=[c.spec_evidence]))

    if leveled:
        for line in leveled.lines:
            if not line.clarification_needed:
                continue
            what = LABEL.get(line.scope_category, line.scope_category.replace("_", " "))
            req = next((r for r in requirements if r.scope_category == line.scope_category), None)
            spec_ref = f" The specification requires it ({_cite(req.evidence)})." if req else ""
            if line.status == "excluded":
                q = f"Your proposal excludes {what} ({_cite(line.evidence)}).{spec_ref} Please provide a price to include it."
            elif line.status == "silent" and req:
                q = f"Your proposal does not mention {what}.{spec_ref} Please confirm it is included, or provide a price."
            elif line.status == "silent":
                q = f"Your proposal does not mention {what}. Please confirm whether it is included, or provide a price."
            else:
                q = f"Please confirm the scope and price for {what}."
            items.append(ClarificationItem(ref=f"scope:{line.scope_category}", question=q,
                                           evidence=[e for e in (line.evidence,) if e]))

    for cond in bid.conditions:
        if cond.type == "price_validity" and cond.days is not None and cond.days < min_price_validity_days:
            items.append(ClarificationItem(
                ref="price_validity",
                question=f"Your pricing is valid for {cond.days} days ({_cite(cond.evidence)}). Please extend price validity "
                         f"to at least {min_price_validity_days} days to allow for award.",
                evidence=[cond.evidence]))
        if cond.type == "escalation":
            items.append(ClarificationItem(
                ref="escalation",
                question=f"Your proposal includes an escalation clause ({_cite(cond.evidence)}). Please provide a firm price or a capped escalation.",
                evidence=[cond.evidence]))

    if delivery and delivery.status in ("late", "at_risk"):
        items.append(ClarificationItem(
            ref="lead_time",
            question=(f"Your quoted lead time ({_cite(bid.lead_time.evidence)}) puts delivery between {delivery.earliest_delivery} "
                      f"and {delivery.latest_delivery}, against a required on-site date of {delivery.need_by}. Please confirm "
                      f"whether an earlier factory slot or expedite option is available, and at what cost."),
            evidence=[e for e in delivery.evidence if e]))
    if bid.lead_time.evidence and bid.lead_time.basis == "unspecified":
        items.append(ClarificationItem(ref="lead_time_basis",
                                       question="Please confirm whether your lead time runs from receipt of order or from approval of submittals.",
                                       evidence=[bid.lead_time.evidence]))

    if not items:
        return None
    lines = [f"Dear {bid.vendor} team,", "",
             f"Thank you for your proposal for {package}. Before we can complete our evaluation, please clarify the following:", ""]
    for n, it in enumerate(items, 1):
        lines.append(f"{n}. {it.question}")
    lines += ["", "Please reply within 3 business days.", "", "Regards,", "Procurement team"]
    return ClarificationDraft(vendor=bid.vendor, subject=f"Clarification request - {package} - {bid.vendor}",
                              body="\n".join(lines), items=items)
