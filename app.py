"""BidProof web UI:  streamlit run app.py
Upload a spec, bids and datasheets (or use the bundled sample) and see every finding with its proof."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from bidproof.pipeline import evaluate_package  # noqa: E402

st.set_page_config(page_title="BidProof - proof-carrying bid evaluation", layout="wide")

STATUS_COLOR = {"complies": "#d9f2e3", "deviates": "#fde2cf", "conflict": "#f8c9c9", "missing": "#fdf1c7", "unclear": "#e6e6e6"}
SCHED = {"on_time": "On time", "at_risk": "At risk", "late": "Late", "unknown": "Unknown"}


def mdx(s: str, **kw):
    """st.markdown without '$...$' being rendered as LaTeX."""
    st.markdown(s.replace("$", "\\$"), **kw)


def money(x):
    return f"${x:,.0f}" if isinstance(x, (int, float)) else "n/a"


def ev_line(e):
    if not e:
        return ""
    badge = {"exact": "verified", "relocated": "verified (locator corrected)", "fuzzy": "near-match"}.get(e["verification"], "UNVERIFIED")
    return f'> "{e["quote"]}"  \n> `{e["doc_id"]}` {e["locator"]} - {badge}'


st.title("BidProof")
st.caption("Proof-carrying procurement agents: every finding quotes its source, a checker verifies the quote, "
           "a skeptic tries to disprove it, and anything uncertain goes to a human.")

with st.sidebar:
    st.header("Package")
    use_sample = st.toggle("Use sample package (Project Alpha switchboards)", value=True)
    spec_f = bid_fs = ds_fs = None
    if not use_sample:
        spec_f = st.file_uploader("Specification section", type=["pdf", "docx", "xlsx", "csv", "txt", "md"])
        bid_fs = st.file_uploader("Vendor bids", type=["pdf", "docx", "xlsx", "csv", "txt", "md"], accept_multiple_files=True)
        ds_fs = st.file_uploader("Manufacturer datasheets (optional)", type=["pdf", "docx", "txt", "md"], accept_multiple_files=True)
    need_by = st.text_input("Need-by date (YYYY-MM-DD, blank = read from spec)", "")
    award_date = st.text_input("Planned award date (YYYY-MM-DD)", "2026-12-15")
    skeptic = st.checkbox("Run skeptic cross-examination", value=True)
    go = st.button("Evaluate package", type="primary", use_container_width=True)


def save(files, folder: Path):
    paths = []
    for f in files or []:
        p = folder / f.name
        p.write_bytes(f.getbuffer())
        paths.append(str(p))
    return paths


if go:
    if use_sample:
        d = ROOT / "samples" / "project_alpha"
        if not d.exists():
            sys.path.insert(0, str(ROOT / "samples"))
            from make_demo import build
            build(d)
        spec_p = str(d / "spec_26_24_13_switchboards.pdf")
        bid_p = sorted(str(p) for p in d.glob("bid_*.pdf"))
        ds_p = sorted(str(p) for p in d.glob("datasheet_*.pdf"))
    else:
        if not spec_f or not bid_fs:
            st.error("Upload a specification and at least one bid.")
            st.stop()
        tmp = Path(tempfile.mkdtemp(prefix="bidproof_"))
        spec_p = save([spec_f], tmp)[0]
        bid_p, ds_p = save(bid_fs, tmp), save(ds_fs, tmp)
    with st.status("Running specialists: spec reader -> bid readers -> 3-way compliance -> skeptic -> leveler -> delivery -> award", expanded=False):
        try:
            st.session_state["result"] = evaluate_package(spec_p, bid_p, ds_p, need_by or None, award_date or None, use_skeptic=skeptic)
        except Exception as e:
            saved = ROOT / "examples" / "sample_output" / "result.json"
            if not (use_sample and saved.exists()):
                st.error(f"The run failed: {e}")
                st.stop()
            st.session_state["result"] = json.loads(saved.read_text(encoding="utf-8"))
            st.warning("The model service is unavailable right now, so this shows the saved result of the same sample run.")

r = st.session_state.get("result")
if not r:
    st.info("Pick the sample package or upload your own documents, then press **Evaluate package**.")
    st.stop()

a = r["award"]
names = {b["doc_id"]: b["vendor"] for b in r["bids"]}
lev = {l["vendor"]: l for l in r["leveling"]}

# ---------------------------------------------------------------- headline
if a["decision"] == "recommend":
    st.success(f"### Recommend award to {a['recommended_vendor']}  \nconfidence {a['confidence']:.2f}")
else:
    st.warning(f"### Human decision required  \n"
               + (f"leading bid: **{a['recommended_vendor']}** - " if a["recommended_vendor"] else "")
               + f"confidence {a['confidence']:.2f}")
for reason in a["reasons"]:
    mdx(f"- {reason}")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Bids evaluated", len(r["bids"]))
c2.metric("Claims dropped (quote not in source)", r["trust"]["claims_dropped_unverifiable_quote"])
c3.metric("Findings sent to human review", r["trust"]["human_review_items"])
c4.metric("Est. cost per run (list price)", f"${r['run']['est_cost_usd']:.3f}",
          f"{r['run']['llm_calls']} model calls, {r['run']['cache_hits']} replayed from cache", delta_color="off")

tab_lev, tab_comp, tab_del, tab_rfi, tab_raw = st.tabs(["True cost", "Compliance (3-way)", "Delivery risk", "Vendor clarifications", "Run log / JSON"])

with tab_lev:
    rows = []
    for rb in a["ranking"]:
        l = lev[rb["vendor"]]
        rows.append({"Vendor": rb["vendor"], "Quoted": l["quoted_total"], "Added back": l["plugs_total"], "Leveled": l["leveled_total"],
                     "Range": f"{money(l['leveled_low'])} - {money(l['leveled_high']) if l['leveled_high'] else 'open (unpriced gap)'}",
                     "Schedule": SCHED.get(rb["schedule_status"]), "Eligible": "yes" if rb["eligible"] else "no",
                     "Critical issues": "; ".join(rb["critical_issues"]) or "-"})
    df = pd.DataFrame(rows)
    st.dataframe(df.style.format({"Quoted": money, "Added back": money, "Leveled": money}), use_container_width=True, hide_index=True)
    st.caption("Quoted price + excluded scope added back = true cost")
    chart = pd.DataFrame({"Quoted": {x["Vendor"]: x["Quoted"] or 0 for x in rows},
                          "Added back (excluded scope)": {x["Vendor"]: x["Added back"] or 0 for x in rows}})
    st.bar_chart(chart, horizontal=True, stack=True, height=220, color=["#4C78A8", "#E45756"])
    for l in r["leveling"]:
        gaps = [x for x in l["lines"] if x["status"] in ("excluded", "silent")]
        if not gaps:
            continue
        with st.expander(f"Scope added back for {l['vendor']} (+{money(l['plugs_total'])})"):
            for x in gaps:
                mdx(f"**{x['scope_category'].replace('_', ' ')}** - {x['status']}"
                            + (f" - skeptic: {x['skeptic_verdict']}" if x.get("skeptic_verdict") else ""))
                if x.get("evidence"):
                    mdx(ev_line(x["evidence"]))
                if x["plug_amount"]:
                    mdx(f"Added **{money(x['plug_amount'])}** = {x['plug_basis']} (range {money(x['plug_low'])}-{money(x['plug_high'])})")
                    for e in x["plug_evidence"]:
                        mdx(ev_line(e))
                else:
                    mdx("**No bidder priced this - not invented. Clarification drafted.**")

with tab_comp:
    reqs = r["spec"]["requirements"]
    matrix = {}
    for doc_id, items in r["compliance"].items():
        for c in items:
            mark = c["status"] + (" (review)" if c["needs_human_review"] else "")
            matrix.setdefault(c["requirement_id"], {})[names[doc_id]] = mark
    mdf = pd.DataFrame([{"Req": q["id"], "Parameter": q["parameter"], "Critical": "yes" if q["critical"] else "",
                         **matrix.get(q["id"], {}), "Requirement": q["requirement"]} for q in reqs
                        if q["id"] in matrix])

    def color(v):
        for k, col in STATUS_COLOR.items():
            if isinstance(v, str) and v.startswith(k):
                return f"background-color: {col}; color: #14213D"
        return ""

    st.dataframe(mdf.style.map(color), use_container_width=True, hide_index=True, height=min(600, 38 + 35 * len(mdf)))
    vendor = st.selectbox("Show proof for", list(r["compliance"].keys()), format_func=lambda k: names[k])
    for c in r["compliance"][vendor]:
        if c["status"] == "complies" and not c["needs_human_review"]:
            continue
        with st.expander(f"{c['requirement_id']} {c['parameter']} - {c['status'].upper()} - confidence {c['confidence']:.2f}"
                         + (" - HUMAN REVIEW" if c["needs_human_review"] else "")):
            st.write(c["explanation"])
            mdx("**Spec**  \n" + ev_line(c["spec_evidence"]))
            if c.get("bid_evidence"):
                mdx("**Bid**  \n" + ev_line(c["bid_evidence"]))
            if c.get("datasheet_evidence"):
                mdx("**Datasheet**  \n" + ev_line(c["datasheet_evidence"]))
            if c.get("skeptic_verdict"):
                mdx(f"**Skeptic:** {c['skeptic_verdict']} - {c.get('skeptic_reason') or ''}")
            for chk in c["checks"]:
                st.caption("check: " + chk)

with tab_del:
    for doc_id, d in r["delivery"].items():
        mdx(f"**{d['vendor']}** - {SCHED[d['status']]}: {d['earliest_delivery']} to {d['latest_delivery']} "
                    f"vs need-by {d['need_by']} (float {d['float_days_best']} / {d['float_days_worst']} days), confidence {d['confidence']:.2f}")
        for x in d["assumptions"]:
            st.caption(x)
        for e in d["evidence"]:
            mdx(ev_line(e))
        st.divider()

with tab_rfi:
    st.caption("Drafts only. Nothing is sent without your approval.")
    for c in r["clarifications"]:
        with st.expander(f"To {c['vendor']} - {len(c['items'])} question(s)"):
            st.text_input("Subject", c["subject"], key=f"s_{c['vendor']}")
            st.text_area("Body", c["body"], height=320, key=f"b_{c['vendor']}")
            if st.button("Approve draft", key=f"a_{c['vendor']}"):
                st.success("Approved - copy it into your email client (BidProof does not send email).")

with tab_raw:
    run = r["run"]
    st.write(f"Models: {', '.join(run['models']) or 'cache'} | LLM calls: {run['llm_calls']} ({run['cache_hits']} cached) | "
             f"tokens {run['input_tokens']:,} in / {run['output_tokens']:,} out | est. ${run['est_cost_usd']:.3f} | {run['wall_seconds']} s")
    st.dataframe(pd.DataFrame(run["calls"]), use_container_width=True, hide_index=True)
    st.download_button("Download result.json", json.dumps(r, indent=2), "bidproof_result.json", "application/json")
    st.json(r, expanded=False)

