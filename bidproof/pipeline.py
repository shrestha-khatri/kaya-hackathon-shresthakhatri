"""The full package evaluation: each specialist's output feeds the next.

spec_reader -> bid_reader (parallel) -> compliance_checker (parallel, 3-way)
  -> skeptic (parallel) -> leveler -> delivery_risk -> clarification_drafter -> award
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import llm as llm_mod
from .agents import skeptic as sk
from .agents.award import recommend_award
from .agents.bid import parse_bid
from .agents.clarify import draft_clarifications
from .agents.compliance import check_compliance
from .agents.delivery import assess_delivery
from .agents.leveling import level_bids, scope_status
from .agents.spec import extract_requirements
from .documents import Document, load_document
from .schema import HUMAN_REVIEW_THRESHOLD

LABELS = {"missing": "does not address", "deviates": "does not meet", "conflict": "contradicts its own datasheet on"}


def _skeptic_claims(bid_doc_id, compliance, scope_lines):
    claims = []
    for c in compliance:
        if c.status == "complies" and not c.critical:
            continue
        if c.status == "complies":
            text = f"The offered equipment complies with: {c.parameter} ({c.spec_evidence.quote})"
        else:
            text = f"The bid {LABELS.get(c.status, 'is unclear on')} requirement: {c.parameter} ({c.spec_evidence.quote})"
        claims.append({"id": c.requirement_id, "claim": text,
                       "evidence": [e.quote for e in (c.bid_evidence, c.datasheet_evidence) if e]})
    for cat, (status, _amt, ev) in scope_lines.items():
        if status == "excluded":
            claims.append({"id": f"scope:{cat}", "claim": f"The bid EXCLUDES {cat.replace('_', ' ')} (it is not part of the bid price)",
                           "evidence": [ev.quote] if ev else []})
        elif status == "silent":
            claims.append({"id": f"scope:{cat}", "claim": f"The bid does not mention {cat.replace('_', ' ')} anywhere", "evidence": []})
    return claims


def evaluate_package(
    spec_path: str | Path,
    bid_paths: list[str | Path],
    datasheet_paths: list[str | Path] | None = None,
    need_by: str | None = None,
    award_date: str | None = None,
    package: str | None = None,
    use_skeptic: bool = True,
) -> dict[str, Any]:
    t0 = time.time()
    llm_mod.reset_log()
    llm = llm_mod.LLM()
    spec_doc = load_document(spec_path, kind="spec")
    bid_docs = [load_document(p, kind="bid") for p in bid_paths]
    ds_docs = [load_document(p, kind="datasheet") for p in (datasheet_paths or [])]
    docs: dict[str, Document] = {d.doc_id: d for d in [spec_doc, *bid_docs, *ds_docs]}

    with ThreadPoolExecutor(max_workers=4) as ex:
        f_spec = ex.submit(extract_requirements, spec_doc, llm)
        f_bids = [ex.submit(parse_bid, d, llm) for d in bid_docs]
        spec = f_spec.result()
        bids = [f.result() for f in f_bids]
    reqs = spec.requirements
    need_by = need_by or spec.need_by_date
    package = package or spec.package_name or Path(spec_path).stem

    with ThreadPoolExecutor(max_workers=4) as ex:
        comp_f = {b.doc_id: ex.submit(check_compliance, reqs, docs[b.doc_id], b, ds_docs, llm) for b in bids}
        compliance = {k: f.result() for k, f in comp_f.items()}

    # what each bid excludes / is silent on (needed by the skeptic and the leveler)
    prelim = {b.doc_id: scope_status(b) for b in bids}
    spec_cats = {r.scope_category for r in reqs if r.scope_category and r.scope_category not in ("equipment", "other")}
    all_cats = set().union(*[set(s) for s in prelim.values()]) | spec_cats if bids else set()
    scope_view = {}
    for b in bids:
        view = {c: v for c, v in prelim[b.doc_id].items() if v[0] == "excluded"}
        for c in all_cats - set(prelim[b.doc_id]):
            view[c] = ("silent", None, None)
        scope_view[b.doc_id] = view

    verdicts: dict[str, dict[str, dict]] = {}
    if use_skeptic:
        with ThreadPoolExecutor(max_workers=4) as ex:
            fut = {
                b.doc_id: ex.submit(sk.cross_examine, _skeptic_claims(b.doc_id, compliance[b.doc_id], scope_view[b.doc_id]),
                                    [docs[b.doc_id], *ds_docs], llm)
                for b in bids
            }
            verdicts = {k: f.result() for k, f in fut.items()}
        for doc_id, items in compliance.items():
            for c in items:
                v = verdicts.get(doc_id, {}).get(c.requirement_id)
                if v is None and c.status == "complies" and not c.critical:
                    continue
                c.skeptic_verdict = v.get("verdict") if v else None
                c.skeptic_reason = v.get("reason") if v else None
                c.confidence = sk.apply(c.confidence, c.skeptic_verdict)
                if c.skeptic_verdict == "refuted":
                    c.checks.append("skeptic refuted this finding -> human review")
                c.needs_human_review = c.confidence < HUMAN_REVIEW_THRESHOLD or c.skeptic_verdict == "refuted"

    leveled = level_bids(bids, reqs, verdicts)
    lev_by = {l.doc_id: l for l in leveled}
    delivery = {
        b.doc_id: assess_delivery(b, need_by, award_date, spec.submittal_days, spec.need_by_evidence, spec.submittal_evidence)
        for b in bids
    }
    clar = [
        d for b in bids
        if (d := draft_clarifications(b, compliance[b.doc_id], lev_by[b.doc_id], delivery[b.doc_id], reqs, package))
    ]
    award = recommend_award(leveled, compliance, delivery)

    run = llm_mod.log_summary()
    run["wall_seconds"] = round(time.time() - t0, 1)
    dropped = len(spec.dropped_claims) + sum(len(b.dropped_claims) for b in bids)
    return {
        "package": package,
        "need_by": need_by,
        "spec": spec.model_dump(),
        "bids": [b.model_dump() for b in bids],
        "compliance": {k: [c.model_dump() for c in v] for k, v in compliance.items()},
        "leveling": [l.model_dump() for l in leveled],
        "delivery": {k: v.model_dump() for k, v in delivery.items()},
        "clarifications": [c.model_dump() for c in clar],
        "award": award.model_dump(),
        "trust": {
            "claims_dropped_unverifiable_quote": dropped,
            "human_review_items": sum(c.needs_human_review for v in compliance.values() for c in v),
            "human_review_threshold": HUMAN_REVIEW_THRESHOLD,
        },
        "run": run,
    }
