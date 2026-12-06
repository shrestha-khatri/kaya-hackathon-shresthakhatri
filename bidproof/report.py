"""Human-readable markdown report from a pipeline result."""
from __future__ import annotations


def _m(x):
    return f"${x:,.0f}" if isinstance(x, (int, float)) else "n/a"


ICON = {"complies": "OK", "deviates": "DEVIATES", "conflict": "CONFLICT", "missing": "MISSING", "unclear": "UNCLEAR"}


def to_markdown(r: dict) -> str:
    a = r["award"]
    out = [f"# BidProof report - {r['package']}", ""]
    if a["decision"] == "recommend":
        out.append(f"**Recommendation: award to {a['recommended_vendor']}** (confidence {a['confidence']:.2f})")
    else:
        out.append(f"**Human decision required** (confidence {a['confidence']:.2f})"
                   + (f" - leading bid: {a['recommended_vendor']}" if a["recommended_vendor"] else ""))
    out += [f"- {x}" for x in a["reasons"]] + ["", "## Leveled bids", "",
            "| Vendor | Quoted | Added back | Leveled (range) | Schedule | Critical issues |", "|---|---|---|---|---|---|"]
    lev = {l["vendor"]: l for l in r["leveling"]}
    for rb in a["ranking"]:
        l = lev[rb["vendor"]]
        rng = f"{_m(l['leveled_total'])} ({_m(l['leveled_low'])} - {_m(l['leveled_high']) if l['leveled_high'] else 'open'})"
        out.append(f"| {rb['vendor']} | {_m(rb['quoted_total'])} | {_m(l['plugs_total'])} | {rng} | {rb['schedule_status']} | "
                   f"{'; '.join(rb['critical_issues']) or '-'} |")

    for l in r["leveling"]:
        adds = [x for x in l["lines"] if x["status"] in ("excluded", "silent")]
        if adds:
            out += ["", f"### Scope gaps - {l['vendor']}"]
            for x in adds:
                src = f' - "{x["evidence"]["quote"]}" ({x["evidence"]["doc_id"]} {x["evidence"]["locator"]})' if x.get("evidence") else ""
                plug = f"added {_m(x['plug_amount'])} ({x['plug_basis']})" if x["plug_amount"] else "NOT PRICED by any bidder - clarification needed"
                out.append(f"- **{x['scope_category']}** {x['status']}{src}: {plug}")

    out += ["", "## Compliance (spec vs bid vs datasheet)"]
    names = {b["doc_id"]: b["vendor"] for b in r["bids"]}
    for doc_id, items in r["compliance"].items():
        out += ["", f"### {names.get(doc_id, doc_id)}"]
        for c in items:
            if c["status"] == "complies" and not c["needs_human_review"]:
                continue
            flag = " (HUMAN REVIEW)" if c["needs_human_review"] else ""
            out.append(f"- {ICON[c['status']]} {c['requirement_id']} {c['parameter']}{flag} - conf {c['confidence']:.2f}: {c['explanation']}")
            for k in ("spec_evidence", "bid_evidence", "datasheet_evidence"):
                e = c.get(k)
                if e:
                    out.append(f"  - {k.split('_')[0]}: \"{e['quote']}\" ({e['doc_id']} {e['locator']}, {e['verification']})")
        ok = sum(1 for c in items if c["status"] == "complies" and not c["needs_human_review"])
        out.append(f"- {ok} requirement(s) verified compliant")

    out += ["", "## Delivery risk"]
    for doc_id, d in r["delivery"].items():
        out.append(f"- **{d['vendor']}**: {d['status']} - delivery {d['earliest_delivery']} to {d['latest_delivery']} vs need-by {d['need_by']}"
                   f" (float {d['float_days_best']} / {d['float_days_worst']} days)")
        out += [f"  - {x}" for x in d["assumptions"]]

    out += ["", "## Clarification drafts (awaiting your approval - nothing has been sent)"]
    for c in r["clarifications"]:
        out += ["", f"**To: {c['vendor']}** - {c['subject']}", "```", c["body"], "```"]

    run, t = r["run"], r["trust"]
    out += ["", "## Run", f"- models: {', '.join(run['models']) or 'cache'}; LLM calls: {run['llm_calls']} ({run['cache_hits']} cached)",
            f"- tokens in/out: {run['input_tokens']:,} / {run['output_tokens']:,}; est. cost ${run['est_cost_usd']:.3f}; wall time {run['wall_seconds']}s",
            f"- claims dropped because their quote was not found in the source: {t['claims_dropped_unverifiable_quote']}",
            f"- findings routed to human review: {t['human_review_items']}"]
    return "\n".join(out)
