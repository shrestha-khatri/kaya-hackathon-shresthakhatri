"""Tests for the parts that must never depend on a model: quote verification,
true-cost leveling, delivery dates and the award gate. Run: python -m pytest -q"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bidproof.agents.delivery import assess_delivery
from bidproof.agents.leveling import level_bids
from bidproof.documents import Document, Segment
from bidproof.schema import BidExtraction, Evidence, LeadTime, ScopeItem
from bidproof.verify import number_in_quote, verify

DOC = Document("bid.pdf", "bid.pdf", "bid", [Segment("p.1", "Total lump sum price: $412,500\nFreight: FOB factory, by others."),
                                              Segment("p.2", "Lead time: 30-34 weeks after approval of submittals.")])


def test_exact_quote_verified():
    assert verify(DOC, "p.1", "Total lump sum price: $412,500").verification == "exact"


def test_wrong_locator_is_corrected():
    ev = verify(DOC, "p.1", "30-34 weeks after approval")
    assert ev.verification == "relocated" and ev.locator == "p.2"


def test_invented_quote_fails():
    assert verify(DOC, "p.1", "Freight included to jobsite at no charge").verification == "failed"


def test_number_must_appear_in_quote():
    assert number_in_quote(412500, "Total lump sum price: $412,500")
    assert not number_in_quote(398000, "Total lump sum price: $412,500")


def _ev(q="x"):
    return Evidence(doc_id="d", locator="p.1", quote=q, verification="exact")


def _bid(doc_id, total, scope):
    return BidExtraction(doc_id=doc_id, vendor=doc_id, total_price=total,
                         scope_items=[ScopeItem(scope_category=c, description=c, status=s, amount=a, evidence=_ev(), confidence=0.9)
                                      for c, s, a in scope])


def test_leveling_plugs_with_median_of_other_bids():
    a = _bid("A", 400000, [("freight", "excluded", None)])
    b = _bid("B", 420000, [("freight", "priced", 10000)])
    c = _bid("C", 430000, [("freight", "priced", 14000)])
    la = {l.vendor: l for l in level_bids([a, b, c])}["A"]
    assert la.plugs_total == 12000 and la.leveled_total == 412000
    assert la.leveled_low == 410000 and la.leveled_high == 414000


def test_leveling_never_invents_unpriced_scope():
    a = _bid("A", 400000, [("training", "excluded", None)])
    b = _bid("B", 420000, [("training", "included", None)])
    la = {l.vendor: l for l in level_bids([a, b])}["A"]
    assert la.plugs_total == 0 and la.unpriced_gaps == ["training"] and la.leveled_high is None


def test_delivery_after_submittal_approval():
    bid = BidExtraction(doc_id="A", vendor="A", lead_time=LeadTime(min_weeks=30, max_weeks=34, basis="after_submittal_approval",
                                                                    evidence=_ev(), confidence=0.95))
    d = assess_delivery(bid, "2027-08-16", "2026-12-15", submittal_days=28)
    assert d.earliest_delivery == "2027-08-10" and d.latest_delivery == "2027-09-07" and d.status == "at_risk"
