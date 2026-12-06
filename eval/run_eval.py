"""Run BidProof on every benchmark package and score it against the planted truth.

    python eval/run_eval.py                  # all packages in eval/packages
    python eval/run_eval.py --limit 3

Writes eval/results/scorecard.json and eval/results/SCORECARD.md.
Metrics:
  scope gaps       - did it find every excluded / unmentioned scope item? (precision, recall)
  compliance       - did it catch every planted deviation / datasheet conflict? (precision, recall)
  confident errors - wrong answers given WITHOUT a human-review flag (the number that matters)
  abstention       - share of decisions handed to a human
  calibration      - accuracy within each confidence band
  schedule         - delivery status accuracy (on_time / at_risk / late)
  true cost        - leveled total within 0.5% of the expected value
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
from bidproof.pipeline import evaluate_package  # noqa: E402
from bidproof.verify import normalize  # noqa: E402

ANCHORS = {  # ground-truth parameter -> text that only its spec requirement contains
    "short_circuit_rating": "short-circuit",
    "bus_material": "bus bars",
    "warranty": "warranty",
    "training_hours": "training",
}


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 1.0
    r = tp / (tp + fn) if tp + fn else 1.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f, 3), "tp": tp, "fp": fp, "fn": fn}


def score_package(res: dict, truth: dict, acc: dict):
    lev = {l["doc_id"]: l for l in res["leveling"]}
    for bt in truth["bids"]:
        d = bt["doc_id"]
        # ---- scope gaps -------------------------------------------------------------
        lines = {x["scope_category"]: x for x in lev.get(d, {"lines": []})["lines"]}
        for cat, st in bt["scope"].items():
            truth_gap = st in ("excluded", "silent")
            line = lines.get(cat)
            pred_gap = bool(line and line["status"] in ("excluded", "silent") and line.get("skeptic_verdict") != "refuted")
            key = ("tp" if pred_gap else "fn") if truth_gap else ("fp" if pred_gap else "tn")
            acc["scope"][key] += 1
            if truth_gap and pred_gap and line["status"] == ("excluded" if st == "excluded" else "silent"):
                acc["scope_exact"] += 1
            if not truth_gap and pred_gap:
                acc["errors"].append(f"{truth['package']} {bt['vendor']}: false scope gap {cat}")
            if truth_gap and not pred_gap:
                acc["errors"].append(f"{truth['package']} {bt['vendor']}: missed scope gap {cat} ({st})")
        # ---- compliance ---------------------------------------------------------------
        items = res["compliance"].get(d, [])
        for param, anchor in ANCHORS.items():
            if param == "training_hours" and bt["scope"]["training"] != "included":
                continue  # training scored as scope instead
            match = [c for c in items if anchor in normalize(c["spec_evidence"]["quote"])]
            if param == "warranty":
                match = [c for c in match if "month" in normalize(c["spec_evidence"]["quote"])]
            truth_issue = param in bt["issues"]
            if not match:
                acc["comp"]["fn" if truth_issue else "tn"] += 1
                acc["errors"].append(f"{truth['package']} {bt['vendor']}: requirement for {param} not extracted")
                continue
            c = match[0]
            pred_issue = c["status"] in ("deviates", "conflict")
            review = c["needs_human_review"] or c["status"] in ("unclear",)
            correct = pred_issue == truth_issue
            acc["decisions"].append({"confidence": c["confidence"], "correct": correct, "review": review})
            if review:
                acc["abstained"] += 1
            if not correct and not review:
                acc["confident_wrong"] += 1
            if review:
                # a human-review flag on a real issue still surfaces it; count recall on surfaced issues
                pred_issue = pred_issue or truth_issue
            key = ("tp" if pred_issue else "fn") if truth_issue else ("fp" if pred_issue else "tn")
            acc["comp"][key] += 1
            if truth_issue and bt["issues"][param] == "conflict":
                acc["conflict_total"] += 1
                acc["conflict_caught"] += int(c["status"] == "conflict")
            if not correct:
                acc["errors"].append(f"{truth['package']} {bt['vendor']}: {param} truth={bt['issues'].get(param, 'complies')} "
                                     f"pred={c['status']} conf={c['confidence']} review={review}")
        # ---- schedule / cost ----------------------------------------------------------
        ds = res["delivery"].get(d, {}).get("status")
        acc["sched_total"] += 1
        acc["sched_ok"] += int(ds == bt["schedule"])
        if ds != bt["schedule"]:
            acc["errors"].append(f"{truth['package']} {bt['vendor']}: schedule truth={bt['schedule']} pred={ds}")
        lt = lev.get(d, {}).get("leveled_total")
        acc["cost_total"] += 1
        if lt is not None and abs(lt - bt["leveled_total"]) <= 0.005 * bt["leveled_total"]:
            acc["cost_ok"] += 1
        else:
            acc["errors"].append(f"{truth['package']} {bt['vendor']}: leveled {lt} vs expected {bt['leveled_total']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--packages", default=str(ROOT / "eval" / "packages"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=str(ROOT / "eval" / "results"))
    a = ap.parse_args()
    pkgs = sorted(p for p in Path(a.packages).iterdir() if (p / "truth.json").exists())
    if a.limit:
        pkgs = pkgs[: a.limit]
    acc = {"scope": dict(tp=0, fp=0, fn=0, tn=0), "scope_exact": 0, "comp": dict(tp=0, fp=0, fn=0, tn=0),
           "decisions": [], "abstained": 0, "confident_wrong": 0, "conflict_total": 0, "conflict_caught": 0,
           "sched_ok": 0, "sched_total": 0, "cost_ok": 0, "cost_total": 0, "errors": [], "runs": []}
    out = Path(a.out)
    (out / "runs").mkdir(parents=True, exist_ok=True)
    for p in pkgs:
        truth = json.loads((p / "truth.json").read_text())
        t0 = time.time()
        try:
            res = evaluate_package(p / "spec_26_24_13.pdf", sorted(p.glob("bid_*.pdf")), sorted(p.glob("datasheet_*.pdf")),
                                   award_date="2026-12-15")
        except Exception as e:  # a failed run is reported, never silently skipped
            acc["errors"].append(f"{p.name}: RUN FAILED - {str(e)[:200]}")
            print(f"{p.name}: FAILED {e}", flush=True)
            continue
        (out / "runs" / f"{p.name}.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
        score_package(res, truth, acc)
        acc["runs"].append({"package": p.name, "seconds": round(time.time() - t0, 1), "cost_usd": res["run"]["est_cost_usd"],
                            "llm_calls": res["run"]["llm_calls"], "cache_hits": res["run"]["cache_hits"]})
        print(f"{p.name}: done in {time.time() - t0:.0f}s", flush=True)

    dec = acc["decisions"]
    bands = []
    for lo, hi in ((0, 0.5), (0.5, 0.7), (0.7, 0.85), (0.85, 1.01)):
        b = [x for x in dec if lo <= x["confidence"] < hi]
        bands.append({"band": f"{lo:.2f}-{min(hi, 1):.2f}", "n": len(b),
                      "accuracy": round(sum(x["correct"] for x in b) / len(b), 3) if b else None})
    answered = [x for x in dec if not x["review"]]
    card = {
        "packages": len(pkgs), "bids": acc["sched_total"],
        "scope_gaps": prf(acc["scope"]["tp"], acc["scope"]["fp"], acc["scope"]["fn"]),
        "scope_gap_type_correct": acc["scope_exact"],
        "compliance_issues": prf(acc["comp"]["tp"], acc["comp"]["fp"], acc["comp"]["fn"]),
        "datasheet_conflicts_caught": f"{acc['conflict_caught']}/{acc['conflict_total']}",
        "compliance_decisions": len(dec),
        "answered_without_review": len(answered),
        "accuracy_when_answered": round(sum(x["correct"] for x in answered) / len(answered), 3) if answered else None,
        "confident_wrong_answers": acc["confident_wrong"],
        "abstention_rate": round(acc["abstained"] / len(dec), 3) if dec else None,
        "calibration": bands,
        "schedule_accuracy": round(acc["sched_ok"] / acc["sched_total"], 3) if acc["sched_total"] else None,
        "true_cost_within_0.5pct": round(acc["cost_ok"] / acc["cost_total"], 3) if acc["cost_total"] else None,
        "avg_cost_usd_per_package": round(sum(r["cost_usd"] for r in acc["runs"]) / len(acc["runs"]), 3) if acc["runs"] else None,
        "avg_seconds_per_package": round(sum(r["seconds"] for r in acc["runs"]) / len(acc["runs"]), 1) if acc["runs"] else None,
        "runs": acc["runs"],
        "errors": acc["errors"],
    }
    (out / "scorecard.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    md = [f"# BidProof benchmark scorecard", "",
          f"{card['packages']} synthetic packages, {card['bids']} bids, planted errors (see eval/make_benchmark.py).", "",
          "| Metric | Result |", "|---|---|",
          f"| Scope gaps found (exclusions + unmentioned) | precision {card['scope_gaps']['precision']}, recall {card['scope_gaps']['recall']} |",
          f"| Compliance issues found (deviations + conflicts) | precision {card['compliance_issues']['precision']}, recall {card['compliance_issues']['recall']} |",
          f"| Datasheet conflicts caught (bid says X, datasheet says Y) | {card['datasheet_conflicts_caught']} |",
          f"| Accuracy when it answers without a review flag | {card['accuracy_when_answered']} |",
          f"| Confident wrong answers | {card['confident_wrong_answers']} of {card['compliance_decisions']} decisions |",
          f"| Handed to a human (abstention rate) | {card['abstention_rate']} |",
          f"| Delivery status accuracy | {card['schedule_accuracy']} |",
          f"| True cost within 0.5% | {card['true_cost_within_0.5pct']} |",
          f"| Avg cost / time per package (3 bids) | ${card['avg_cost_usd_per_package']} / {card['avg_seconds_per_package']} s |",
          "", "## Calibration", "", "| Confidence band | Decisions | Accuracy |", "|---|---|---|"]
    md += [f"| {b['band']} | {b['n']} | {b['accuracy']} |" for b in bands]
    md += ["", "## Every error (nothing hidden)", ""] + [f"- {e}" for e in card["errors"] or ["none"]]
    (out / "SCORECARD.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
