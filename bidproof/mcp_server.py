"""MCP server: exposes every BidProof specialist as a tool Amber can call directly.

Run:   python -m bidproof.mcp_server            (stdio transport, for MCP clients)
       python -m bidproof.mcp_server --http     (streamable HTTP on :8765)

Each specialist works alone (Amber can call just the one it needs) and they share
one data format, so the output of one tool is valid input to the next.
"""
from __future__ import annotations

import sys
from typing import Any

from mcp.server.fastmcp import FastMCP

from . import llm as llm_mod
from .agents.award import recommend_award
from .agents.bid import parse_bid
from .agents.clarify import draft_clarifications
from .agents.compliance import check_compliance
from .agents.delivery import assess_delivery
from .agents.leveling import level_bids
from .agents.spec import extract_requirements
from .documents import load_document
from .pipeline import evaluate_package as _evaluate
from .schema import (
    BidExtraction,
    ComplianceItem,
    DeliveryAssessment,
    LeveledBid,
    Requirement,
)

mcp = FastMCP(
    "bidproof",
    instructions=(
        "Proof-carrying procurement specialists for construction. Every finding carries a verbatim quote "
        "that has been machine-checked against the source document, a confidence score, and a "
        "needs_human_review flag. Never present a finding with needs_human_review=true as settled. "
        "Clarification emails are drafts only (status draft_awaiting_approval): a human must approve before sending. "
        "Use evaluate_package for the end-to-end job, or call the individual specialists."
    ),
)


def _with_run(payload: dict[str, Any]) -> dict[str, Any]:
    payload["run"] = {k: v for k, v in llm_mod.log_summary().items() if k != "calls"}
    return payload


@mcp.tool()
def evaluate_package(
    spec_path: str,
    bid_paths: list[str],
    datasheet_paths: list[str] | None = None,
    need_by: str | None = None,
    award_date: str | None = None,
) -> dict:
    """End-to-end bid evaluation for one procurement package.
    Inputs: file paths (PDF/DOCX/XLSX/CSV/TXT) for the spec section, each vendor bid and optional
    manufacturer datasheets; optional need_by and award_date (YYYY-MM-DD).
    Returns requirements, parsed bids, three-way compliance, leveled 'true cost', delivery risk,
    clarification drafts and an award recommendation (or a hand-off to a human), all with citations."""
    return _evaluate(spec_path, bid_paths, datasheet_paths, need_by, award_date)


@mcp.tool()
def extract_requirements_tool(spec_path: str) -> dict:
    """Spec reader: returns the checklist of requirements in a specification section, each with a
    verified quote (doc, page, text), category, numeric value/unit, criticality and the need-by date."""
    llm_mod.reset_log()
    return _with_run(extract_requirements(load_document(spec_path, kind="spec")).model_dump())


@mcp.tool()
def parse_bid_tool(bid_path: str) -> dict:
    """Bid reader: returns vendor, total price, every priced/included/excluded scope item, commercial
    conditions (validity, escalation), lead time with its basis, offered products and technical claims.
    Every field is backed by a verified quote; unverifiable claims are listed in dropped_claims."""
    llm_mod.reset_log()
    return _with_run(parse_bid(load_document(bid_path, kind="bid")).model_dump())


@mcp.tool()
def check_compliance_tool(requirements: list[dict], bid_path: str, bid: dict, datasheet_paths: list[str] | None = None) -> dict:
    """Three-way compliance: spec requirements (from extract_requirements_tool) vs the bid (from
    parse_bid_tool) vs matching manufacturer datasheets. Status per requirement: complies / deviates /
    conflict (bid claims X, datasheet shows Y) / missing / unclear, with quotes from each document."""
    llm_mod.reset_log()
    reqs = [Requirement(**r) for r in requirements]
    items = check_compliance(reqs, load_document(bid_path, kind="bid"), BidExtraction(**bid),
                             [load_document(p, kind="datasheet") for p in (datasheet_paths or [])])
    return _with_run({"items": [i.model_dump() for i in items]})


@mcp.tool()
def level_bids_tool(bids: list[dict], requirements: list[dict] | None = None) -> dict:
    """Deterministic bid leveling: puts bids (from parse_bid_tool) on a common scope and adds back
    excluded or unmentioned scope using what the other bidders charged (median, min-max range, cited).
    Never invents a price: scope nobody priced is returned in unpriced_gaps."""
    lev = level_bids([BidExtraction(**b) for b in bids], [Requirement(**r) for r in (requirements or [])])
    return {"leveled": [l.model_dump() for l in lev]}


@mcp.tool()
def assess_delivery_tool(bid: dict, need_by: str, award_date: str | None = None, submittal_days: int | None = None) -> dict:
    """Delivery risk for one bid: earliest/latest delivery from the vendor's own quoted lead time and
    basis (ARO vs after submittal approval), float against need_by, status on_time/at_risk/late/unknown,
    and every assumption written out."""
    return assess_delivery(BidExtraction(**bid), need_by, award_date, submittal_days).model_dump()


@mcp.tool()
def draft_clarifications_tool(bid: dict, compliance: list[dict], leveled: dict | None = None,
                              delivery: dict | None = None, requirements: list[dict] | None = None,
                              package: str = "the package") -> dict:
    """Turns gaps, conflicts and uncertainties for one bid into a vendor clarification email.
    Always a DRAFT (status draft_awaiting_approval) - this tool never sends anything."""
    d = draft_clarifications(BidExtraction(**bid), [ComplianceItem(**c) for c in compliance],
                             LeveledBid(**leveled) if leveled else None,
                             DeliveryAssessment(**delivery) if delivery else None,
                             [Requirement(**r) for r in (requirements or [])], package)
    return d.model_dump() if d else {"items": [], "note": "nothing to clarify"}


@mcp.tool()
def recommend_award_tool(leveled: list[dict], compliance: dict[str, list[dict]], delivery: dict[str, dict]) -> dict:
    """Award recommendation from leveled bids, compliance (keyed by bid doc_id) and delivery (keyed by
    bid doc_id). Recommends only when confidence >= 0.70; otherwise returns human_decision_required
    with the reasons."""
    rec = recommend_award([LeveledBid(**l) for l in leveled],
                          {k: [ComplianceItem(**c) for c in v] for k, v in compliance.items()},
                          {k: DeliveryAssessment(**v) for k, v in delivery.items()})
    return rec.model_dump()


def main():
    if "--http" in sys.argv:
        mcp.settings.port = 8765
        mcp.run(transport="streamable-http")
    else:
        mcp.run()


if __name__ == "__main__":
    main()
