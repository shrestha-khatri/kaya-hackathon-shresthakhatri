"""Skeptic: an independent second pass that tries to DISPROVE each finding before it
reaches a person. Findings it refutes or cannot confirm go to human review instead
of being reported as fact."""
from __future__ import annotations

import json
import os

from ..documents import Document
from ..llm import LLM

SYSTEM = """You are an adversarial reviewer. Another analyst produced findings about a vendor bid.
Your job is to try to DISPROVE each one using only the documents below. Be strict:
- "supported": the documents clearly back the finding.
- "refuted": the documents contradict it (e.g. the item the analyst says is missing/excluded IS
  actually included somewhere, or the value is different). Give the exact counter-quote.
- "insufficient": the documents do not let you decide either way.
Return JSON."""

PROMPT = """FINDINGS TO CHALLENGE:
{claims}

Return: {{"verdicts": [{{"id": str, "verdict": "supported"|"refuted"|"insufficient", "reason": str, "counter_quote": str|null}}]}}

{docs}"""


def cross_examine(claims: list[dict], docs: list[Document], llm: LLM | None = None) -> dict[str, dict]:
    """claims: [{"id", "claim", "evidence": [quotes]}] -> {id: {"verdict", "reason", "counter_quote"}}"""
    if not claims:
        return {}
    base = llm or LLM()
    # a DIFFERENT model cross-examines the first one (independent errors); override with env
    model = os.getenv("BIDPROOF_SKEPTIC_MODEL") or ("gemini-3.5-flash" if base.provider == "gemini" else None)
    llm = LLM(provider=base.provider, model=model) if model else base
    raw = llm.json(
        SYSTEM,
        PROMPT.format(claims=json.dumps(claims, indent=1), docs="\n\n".join(d.render() for d in docs)),
        agent="skeptic",
    )
    out = {}
    for v in raw.get("verdicts", []) or []:
        if v.get("verdict") in ("supported", "refuted", "insufficient"):
            out[str(v.get("id"))] = v
    return out


FACTOR = {"supported": 1.06, "insufficient": 0.7, "refuted": 0.4, None: 0.85}


def apply(conf: float, verdict: str | None) -> float:
    return round(min(0.97, conf * FACTOR.get(verdict, 0.85)), 2)
