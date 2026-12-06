"""CLI:  python -m bidproof --spec SPEC --bids B1 B2 ... [--datasheets D1 ...] [--need-by YYYY-MM-DD]
       python -m bidproof demo      # runs the bundled Project Alpha package
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="bidproof", description="Proof-carrying bid evaluation")
    ap.add_argument("mode", nargs="?", default="run", choices=["run", "demo"])
    ap.add_argument("--spec")
    ap.add_argument("--bids", nargs="*", default=[])
    ap.add_argument("--datasheets", nargs="*", default=[])
    ap.add_argument("--need-by")
    ap.add_argument("--award-date")
    ap.add_argument("--package")
    ap.add_argument("--no-skeptic", action="store_true")
    ap.add_argument("--out", default="out", help="folder for result.json and report.md")
    a = ap.parse_args(argv)

    if a.mode == "demo":
        d = ROOT / "samples" / "project_alpha"
        if not d.exists():
            sys.path.insert(0, str(ROOT / "samples"))
            from make_demo import build
            build(d)
        a.spec = str(d / "spec_26_24_13_switchboards.pdf")
        a.bids = sorted(str(p) for p in d.glob("bid_*.pdf"))
        a.datasheets = sorted(str(p) for p in d.glob("datasheet_*.pdf"))
        a.award_date = a.award_date or "2026-12-15"
    if not a.spec or not a.bids:
        ap.error("--spec and --bids are required (or use: python -m bidproof demo)")

    from .pipeline import evaluate_package
    from .report import to_markdown

    res = evaluate_package(a.spec, a.bids, a.datasheets, a.need_by, a.award_date, a.package, use_skeptic=not a.no_skeptic)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    md = to_markdown(res)
    (out / "report.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"\nSaved {out / 'result.json'} and {out / 'report.md'}")


if __name__ == "__main__":
    main()
