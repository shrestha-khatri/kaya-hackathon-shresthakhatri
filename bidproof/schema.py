"""Shared data formats. Every specialist reads and writes these, so the output of
one agent feeds the next without glue code (and Amber can call any of them alone).
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

SCOPE_CATEGORIES = [
    "equipment",
    "freight",
    "offloading_rigging",
    "installation",
    "startup_commissioning",
    "field_testing",
    "factory_testing",
    "training",
    "spare_parts",
    "extended_warranty",
    "submittals_drawings",
    "taxes",
    "bonds_insurance",
    "other",
]

HUMAN_REVIEW_THRESHOLD = 0.70


class Evidence(BaseModel):
    doc_id: str
    locator: str = Field(description="page / sheet!row / line range inside doc_id")
    quote: str = Field(description="verbatim text from the source")
    verification: Literal["exact", "relocated", "fuzzy", "failed"] = "failed"
    match_score: float = 0.0


class Requirement(BaseModel):
    id: str
    category: str
    parameter: str
    requirement: str
    comparator: Optional[str] = None
    value: Optional[float] = None
    unit: Optional[str] = None
    scope_category: Optional[str] = None
    critical: bool = False
    evidence: Evidence
    confidence: float


class SpecExtraction(BaseModel):
    doc_id: str
    package_name: Optional[str] = None
    need_by_date: Optional[str] = None
    need_by_evidence: Optional[Evidence] = None
    submittal_days: Optional[int] = None
    submittal_evidence: Optional[Evidence] = None
    requirements: list[Requirement] = []
    dropped_claims: list[dict] = []


class ScopeItem(BaseModel):
    scope_category: str
    description: str
    status: Literal["priced", "included", "excluded", "allowance"]
    amount: Optional[float] = None
    evidence: Evidence
    confidence: float


class Condition(BaseModel):
    type: str
    text: str
    days: Optional[int] = None
    evidence: Evidence
    confidence: float


class LeadTime(BaseModel):
    min_weeks: Optional[float] = None
    max_weeks: Optional[float] = None
    basis: Literal["ARO", "after_submittal_approval", "unspecified"] = "unspecified"
    evidence: Optional[Evidence] = None
    confidence: float = 0.0


class TechnicalClaim(BaseModel):
    parameter: str
    value_text: str
    value: Optional[float] = None
    unit: Optional[str] = None
    evidence: Evidence


class QuotedProduct(BaseModel):
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    description: str = ""
    evidence: Evidence


class BidExtraction(BaseModel):
    doc_id: str
    vendor: str
    total_price: Optional[float] = None
    currency: str = "USD"
    total_price_evidence: Optional[Evidence] = None
    scope_items: list[ScopeItem] = []
    conditions: list[Condition] = []
    lead_time: LeadTime = LeadTime()
    products: list[QuotedProduct] = []
    technical_claims: list[TechnicalClaim] = []
    dropped_claims: list[dict] = []
    needs_human_review: list[str] = []


class ComplianceItem(BaseModel):
    requirement_id: str
    parameter: str
    critical: bool
    status: Literal["complies", "deviates", "conflict", "missing", "unclear"]
    offered: Optional[str] = None
    bid_value: Optional[float] = None
    datasheet_value: Optional[float] = None
    spec_evidence: Evidence
    bid_evidence: Optional[Evidence] = None
    datasheet_evidence: Optional[Evidence] = None
    explanation: str = ""
    checks: list[str] = []
    skeptic_verdict: Optional[str] = None
    skeptic_reason: Optional[str] = None
    confidence: float
    needs_human_review: bool


class LevelingLine(BaseModel):
    scope_category: str
    status: Literal["priced", "included", "excluded", "silent", "allowance"]
    amount: Optional[float] = None
    plug_amount: Optional[float] = None
    plug_low: Optional[float] = None
    plug_high: Optional[float] = None
    plug_basis: Optional[str] = None
    plug_evidence: list[Evidence] = []
    evidence: Optional[Evidence] = None
    spec_required: bool = False
    skeptic_verdict: Optional[str] = None
    confidence: float = 1.0
    clarification_needed: bool = False


class LeveledBid(BaseModel):
    vendor: str
    doc_id: str
    quoted_total: Optional[float]
    plugs_total: float
    leveled_total: Optional[float]
    leveled_low: Optional[float]
    leveled_high: Optional[float]
    lines: list[LevelingLine]
    unpriced_gaps: list[str]
    confidence: float


class DeliveryAssessment(BaseModel):
    vendor: str
    need_by: Optional[str]
    award_date: str
    earliest_delivery: Optional[str]
    latest_delivery: Optional[str]
    float_days_best: Optional[int]
    float_days_worst: Optional[int]
    status: Literal["on_time", "at_risk", "late", "unknown"]
    assumptions: list[str]
    evidence: list[Evidence]
    confidence: float
    needs_human_review: bool


class ClarificationItem(BaseModel):
    ref: str
    question: str
    evidence: list[Evidence] = []


class ClarificationDraft(BaseModel):
    vendor: str
    subject: str
    body: str
    items: list[ClarificationItem]
    status: Literal["draft_awaiting_approval"] = "draft_awaiting_approval"


class RankedBid(BaseModel):
    vendor: str
    quoted_total: Optional[float]
    leveled_total: Optional[float]
    critical_issues: list[str]
    schedule_status: str
    eligible: bool


class AwardRecommendation(BaseModel):
    decision: Literal["recommend", "human_decision_required"]
    recommended_vendor: Optional[str]
    ranking: list[RankedBid]
    reasons: list[str]
    confidence: float
    needs_human_review: bool
