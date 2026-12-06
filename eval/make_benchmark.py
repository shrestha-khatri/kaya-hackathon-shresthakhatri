"""Generate a benchmark of synthetic bid packages with PLANTED errors and ground truth.

Each package = 1 spec + 3 bids + 3 datasheets (PDF). Planted errors:
  - exclusions (5 phrasings each, sometimes buried in terms & conditions)
  - silent scope (item never mentioned)
  - datasheet conflicts (bid letter claims the spec rating, datasheet shows less)
  - explicit deviations (lower rating, aluminum bus, short warranty, fewer training hours)
  - schedule misses (lead time vs need-by, ARO vs after-approval basis)
Ground truth is written to truth.json next to the PDFs. Fully reproducible (seeded).

    python eval/make_benchmark.py --n 8 --seed 7
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "samples"))
from generator import BidParams, Datasheet, SpecParams, bid_text, datasheet_text, spec_text, to_pdf  # noqa: E402

NAMES = ["Ashgrove", "Birchfield", "Cedarline", "Dunmore", "Elmstead", "Fernhill", "Glenrock", "Hartwell",
         "Ivydale", "Juniper Ridge", "Kestrel", "Larchmont", "Marlowe", "Northcote", "Oakhurst", "Pinecrest"]
SUFFIX = ["Electric Supply", "Power Equipment", "Switchgear Co.", "Electrical Distributors", "Power Systems"]
CITIES = ["Pune, India", "Ahmedabad, India", "Chennai, India", "Hyderabad, India", "Bengaluru, India", "Noida, India"]
SCOPES = ["freight", "startup_commissioning", "field_testing", "training", "spare_parts"]
PRICE_RANGE = {"freight": (7000, 15000), "startup_commissioning": (11000, 19000), "field_testing": (8000, 15000),
               "training": (2000, 5000), "spare_parts": (3000, 9000)}
AWARD = date(2026, 12, 15)


def make_package(rng: random.Random, idx: int, out: Path) -> dict:
    spec = SpecParams(sccr_ka=rng.choice([65, 85, 100]), warranty_months=rng.choice([18, 24, 36]),
                      training_hours=rng.choice([4, 8, 16]),
                      need_by=(date(2027, 6, 1) + timedelta(days=rng.randint(0, 120))).isoformat())
    to_pdf(spec_text(spec), out / "spec_26_24_13.pdf")
    submittal = spec.submittal_prep_days + spec.review_days
    names = rng.sample(NAMES, 3)
    bids_truth = []
    bids = []
    for k, nm in enumerate(names):
        vendor = f"{nm} {rng.choice(SUFFIX)} (fictional)"
        issues = {}
        # --- product + ratings -------------------------------------------------------
        ds_sccr, claim = spec.sccr_ka, spec.sccr_ka
        r = rng.random()
        if r < 0.25:   # datasheet conflict
            ds_sccr = rng.choice([v for v in (42, 50, 65, 85) if v < spec.sccr_ka])
            issues["short_circuit_rating"] = "conflict"
        elif r < 0.37:  # explicit lower rating
            ds_sccr = claim = rng.choice([v for v in (42, 50, 65, 85) if v < spec.sccr_ka])
            issues["short_circuit_rating"] = "deviates"
        else:
            ds_sccr = rng.choice([v for v in (65, 85, 100, 150) if v >= spec.sccr_ka])
        alum = rng.random() < 0.2
        if alum:
            issues["bus_material"] = "deviates"
        mfr = nm.split()[0]
        ds = Datasheet(f"{mfr} Electric Mfg.", f"{mfr[:3].upper()}-Line", f"{mfr[:2].upper()}{rng.randint(10, 99)}-SB-{rng.choice([4000, 5000])}",
                       sccr_ka=ds_sccr, bus="aluminum" if alum else "copper")
        # --- warranty / training ---------------------------------------------------------
        wm = spec.warranty_months
        if rng.random() < 0.3:
            wm = rng.choice([v for v in (12, 18) if v < spec.warranty_months] or [12])
            issues["warranty"] = "deviates"
        # --- scope ---------------------------------------------------------------------
        scope, truth_scope = {}, {}
        for cat in SCOPES:
            x = rng.random()
            if cat == "training":
                st = "included" if x < 0.6 else ("excluded" if x < 0.8 else "silent")
            else:
                st = "priced" if x < 0.5 else ("included" if x < 0.62 else ("excluded" if x < 0.85 else "silent"))
            truth_scope[cat] = st
            if st == "priced":
                lo, hi = PRICE_RANGE[cat]
                scope[cat] = ("priced", round(rng.randint(lo, hi), -2))
            elif st == "included":
                scope[cat] = ("included",)
            elif st == "excluded":
                scope[cat] = ("excluded", rng.randint(0, 4))
        training_text = None
        if truth_scope["training"] == "included":
            hrs = spec.training_hours
            if rng.random() < 0.25:
                hrs = max(2, spec.training_hours // 2)
                issues["training_hours"] = "deviates"
            training_text = f"Owner training: {hrs} hours on site, included"
        # --- lead time -------------------------------------------------------------------
        lo = rng.randint(18, 44)
        hi = lo if rng.random() < 0.4 else lo + rng.choice([2, 4, 6])
        basis = rng.choice(["ARO", "approval"])
        start = AWARD + timedelta(days=submittal if basis == "approval" else 0)
        earliest, latest = start + timedelta(weeks=lo), start + timedelta(weeks=hi)
        nb = date.fromisoformat(spec.need_by)
        sched = "on_time" if (nb - latest).days >= 14 else ("at_risk" if (nb - earliest).days >= 0 else "late")

        b = BidParams(vendor=vendor, letter="ABC"[k], city=rng.choice(CITIES), quote_no=f"Q-{rng.randint(10000, 99999)}",
                      equipment=round(rng.randint(360000, 470000), -2), product=ds, scope=scope, sccr_claim_ka=claim,
                      bus_claim="tin-plated aluminum" if alum else "copper, silver-plated",
                      warranty_text=f"{wm} months from date of substantial completion", training_text=training_text,
                      lead=(lo, hi, basis), validity_days=rng.choice([10, 15, 30, 45, 60]), escalation=rng.random() < 0.3,
                      bury_exclusions_in_terms=rng.random() < 0.5)
        bids.append(b)
        slug = nm.split()[0].lower()
        to_pdf(bid_text(b, spec.project), out / f"bid_{slug}.pdf")
        to_pdf(datasheet_text(ds), out / f"datasheet_{slug}.pdf")
        total = b.equipment + sum(v[1] for v in scope.values() if v[0] == "priced")
        bids_truth.append({"doc_id": f"bid_{slug}.pdf", "vendor": vendor, "total": total, "scope": truth_scope,
                           "prices": {c: v[1] for c, v in scope.items() if v[0] == "priced"},
                           "issues": issues, "schedule": sched})

    # expected leveled totals with the same documented plug rule (median of other bidders)
    for bt in bids_truth:
        add = 0.0
        for cat in SCOPES:
            if bt["scope"][cat] in ("excluded", "silent"):
                others = [o["prices"][cat] for o in bids_truth if o is not bt and cat in o["prices"]]
                add += median(others) if others else 0
        bt["leveled_total"] = bt["total"] + add
    truth = {"package": f"pkg{idx:02d}", "spec": spec.__dict__, "bids": bids_truth}
    (out / "truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    return truth


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=str(ROOT / "eval" / "packages"))
    a = ap.parse_args()
    rng = random.Random(a.seed)
    for i in range(1, a.n + 1):
        make_package(rng, i, Path(a.out) / f"pkg{i:02d}")
    print(f"wrote {a.n} packages to {a.out}")


if __name__ == "__main__":
    main()
