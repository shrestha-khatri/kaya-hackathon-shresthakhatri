# BidProof: proof-carrying procurement agents

**Track 03, Vertical Agents (Amber sub-agents).** A suite of procurement specialists that Amber can call over MCP. They read a spec section, the vendor bids and the manufacturer datasheets, and return:

- a **three-way compliance check**: spec vs. bid vs. the datasheet of the product actually quoted
- **bid leveling with "true cost"**: excluded scope is added back at what the other bidders charged
- **delivery risk** against the need-by date
- **clarification emails** ready for the buyer to approve
- an **award recommendation**, or a hand-off to a human when the evidence is not strong enough

Every finding is **proof-carrying**: it carries a verbatim quote and its location (document, page, row). A plain-code checker with no AI confirms the quote really exists in the source; if it doesn't, the claim is dropped. An adversarial skeptic pass then cross-examines each finding and tries to disprove it. Anything uncertain is flagged `needs_human_review` instead of being guessed.

> The demo moment: Alderbank's bid looks **$36k cheaper**. BidProof shows it is actually **$1k more expensive** once freight, start-up and testing are added back. Its letter also claims a 65 kA rating that its own datasheet says it can't meet (50 kA). And here are the three emails to send.

## Results at a glance

Benchmark of 8 generated packages (24 bids) with planted errors. Full scorecard and every error: [eval/results/SCORECARD.md](eval/results/SCORECARD.md).

| Metric | Result |
|---|---|
| Compliance issues found (deviations + datasheet conflicts) | 23 / 23, with 0 false alarms |
| Datasheet conflicts caught (bid claims X, datasheet shows Y) | 6 / 6 |
| Hidden exclusions and unmentioned scope found | 43 / 44, with 0 false alarms |
| Confident wrong answers | 0 of 83 compliance decisions |
| Delivery status (on time / at risk / late) | 24 / 24 |
| True cost within 0.5% of expected | 24 / 24 |
| Average cost per package (spec + 3 bids + 3 datasheets) | $0.045 at list price, 10 model calls |

The benchmark is synthetic: real bids are messier, and that is why anything uncertain is routed to a human. It ran entirely on `gemini-3.5-flash-lite` (the stronger skeptic model was rate-limited on the free tier). Reproduce it with the commands in [Accuracy](#accuracy-benchmark-with-planted-errors).

---

## Why this is different

| Typical bid-comparison bot | BidProof |
|---|---|
| The model writes the answer | **The model proposes, code checks.** Quotes are verified against the source; numbers must appear in their own quote |
| A confidence number the model makes up | Confidence is **computed** from quote verification × an independent skeptic verdict × deterministic checks |
| Compares bids with each other | **Cross-checks against the datasheet** of the quoted model (record linking by model number) |
| "Bid A excludes freight" | **Prices the gap** with the other bidders' cited line items (median, min-max range). If nobody priced it, no number is invented |
| Says it's accurate | **Publishes a scorecard** from a benchmark with planted errors, listing every error ([eval/results/SCORECARD.md](eval/results/SCORECARD.md)) |
| One cloud model | Works with **any provider**: Gemini, Anthropic, OpenAI-compatible, or **fully offline with Ollama** |

## See the output without running anything

[examples/sample_output/report.md](examples/sample_output/report.md) is the full report BidProof produced for the bundled package, and [result.json](examples/sample_output/result.json) is the same result as structured JSON, the way Amber receives it.

## Quick start (about 2 minutes, Python 3.10+)

```bash
git clone https://github.com/shrestha-khatri/kaya-hackathon-shresthakhatri.git
cd kaya-hackathon-shresthakhatri
pip install -r requirements.txt
cp .env.example .env          # Windows: copy .env.example .env
                              # then add GEMINI_API_KEY (free at https://aistudio.google.com), or choose another provider
python -m bidproof demo       # runs the bundled Project Alpha package and prints the report
streamlit run app.py          # web UI: use the sample, or upload your own spec, bids and datasheets
python -m pytest -q           # unit tests for the deterministic logic
```

Your own documents (PDF, DOCX, XLSX, CSV, TXT or MD):

```bash
python -m bidproof --spec spec.pdf --bids bidA.pdf bidB.docx bidC.xlsx --datasheets ds1.pdf ds2.pdf \
                   --need-by 2027-08-16 --award-date 2026-12-15 --out out/
```

The command writes `out/result.json` (structured, for agents) and `out/report.md` (for people).

## Use from Amber (MCP)

```bash
python -m bidproof.mcp_server          # stdio
python -m bidproof.mcp_server --http   # streamable HTTP on :8765
```

A working client example that calls the server the way Amber would: `python examples/mcp_client_demo.py`.

MCP client config:

```json
{ "mcpServers": { "bidproof": { "command": "python", "args": ["-m", "bidproof.mcp_server"], "cwd": "/path/to/bidproof" } } }
```

| Tool | Input | Output |
|---|---|---|
| `evaluate_package` | spec, bids, datasheets (paths), need_by, award_date | everything below, end to end |
| `extract_requirements_tool` | spec path | requirements with category, value/unit, criticality and verified quote; need-by date |
| `parse_bid_tool` | bid path | total, scope items (priced / included / excluded), conditions, lead time and basis, products, claims |
| `check_compliance_tool` | requirements, bid, datasheets | per requirement: complies / deviates / **conflict** / missing / unclear, with spec, bid and datasheet quotes |
| `level_bids_tool` | parsed bids, requirements | quoted, added-back and leveled totals with range; unpriced gaps |
| `assess_delivery_tool` | parsed bid, need_by | earliest/latest delivery, float, on_time / at_risk / late, assumptions |
| `draft_clarifications_tool` | bid, compliance, leveling, delivery | vendor email, always `draft_awaiting_approval` (never sent) |
| `recommend_award_tool` | leveled, compliance, delivery | `recommend` or `human_decision_required`, with reasons |

Each tool works on its own, and all of them share one schema ([bidproof/schema.py](bidproof/schema.py)), so one tool's output is valid input to the next.

## How it works

```
spec ──► spec_reader ─────────────┐
bids ──► bid_reader (parallel) ───┼──► compliance_checker (3-way, parallel) ──► skeptic (adversarial)
datasheets ───────────────────────┘                │                                   │
                                                   ▼                                   ▼
                                  leveler (code) ─► delivery_risk (code) ─► clarifications (templates) ─► award (code)
```

- **LLM agents** (reading only): `spec_reader`, `bid_reader`, `compliance_checker`, `skeptic`.
- **Deterministic code** (no AI, so it can't make anything up): quote verification, numeric cross-checks (for example a bid that claims 65 kA while its datasheet says 50 kA → `conflict`), record linking (a datasheet is used only if it names the quoted model or manufacturer), true-cost leveling, delivery dates, clarification templates and the award gate.
- **Confidence** = base × quote verification (exact 1.0 / relocated 0.95 / fuzzy 0.8 / failed → dropped) × skeptic factor (supported 1.06 / insufficient 0.7 / refuted 0.4), capped at 0.97. Anything below **0.70** goes to human review. The award is recommended only when the leading bid has no unresolved critical item and is clearly ahead on leveled cost.
- Every model call is logged with model, tokens, seconds and estimated cost, and cached on disk, so re-runs are free and identical.
- The bundled sample ships with its recorded model answers ([samples/project_alpha_cache/](samples/project_alpha_cache)), so the demo runs in about a second with no API key, and the run log marks those calls as replayed. Your own documents always call the model. Set `BIDPROOF_CACHE=0` to force live calls on the sample too.

## Models, cost and speed

| Role | Default model | Why |
|---|---|---|
| Readers and compliance | `gemini-3.5-flash-lite` | fast and cheap; the code checks keep it honest |
| Skeptic | `gemini-3.5-flash` | a different, stronger model, so the two models' errors are less likely to line up. If it is rate-limited, the call falls back to `gemini-3.5-flash-lite`, and the run log records which model answered |

Per package (1 spec + 3 bids + 3 datasheets), measured over the benchmark: **10 model calls, about 37k tokens, $0.045 on average at list price**, and **about 55 s of model time**. On the free tier, BidProof throttles itself to stay under the rate limits, which stretched benchmark runs to about 4 minutes per package. Prices used for the estimate are in [bidproof/llm.py](bidproof/llm.py). Switch models with `BIDPROOF_MODEL` / `BIDPROOF_SKEPTIC_MODEL`, or switch provider with `BIDPROOF_PROVIDER=anthropic|openai|ollama`. With `ollama` nothing leaves the machine (private deployment).

## Accuracy: benchmark with planted errors

```bash
python eval/make_benchmark.py --n 8 --seed 7     # generate packages + ground truth
python eval/run_eval.py                          # run and score -> eval/results/SCORECARD.md
```

Each package plants exclusions (several phrasings, sometimes buried in terms and conditions), unmentioned scope, datasheet conflicts, explicit deviations (rating, aluminum bus, warranty, training hours) and schedule misses. The scorecard reports precision and recall, **confident wrong answers**, abstention rate, calibration by confidence band, schedule accuracy and true-cost accuracy, and lists **every error**. See [eval/results/SCORECARD.md](eval/results/SCORECARD.md).

Deterministic logic has unit tests: `python -m pytest -q`.

## Data: what it is and how it was made

- **All sample documents are synthetic** and generated by [samples/generator.py](samples/generator.py). The companies, products and model numbers are fictional, and every page is stamped *"SYNTHETIC SAMPLE DOCUMENT"*.
- The spec follows the public **CSI MasterFormat** layout (Section 26 24 13, Switchboards). It names real public standards (UL 891, NEC 240.87, ANSI/NETA ATS) by title only.
- No confidential or client data is used. Bid phrasings (FOB factory, "by others", price validity, escalation clauses) reflect common industry practice.

## Limits (honest)

- Scanned PDFs need OCR first; text PDFs, DOCX, XLSX, CSV and TXT work directly.
- Plugs use the other bidders' prices. With only one other bidder the range is a single point, and with none the gap is flagged, not priced.
- Lead-time ranges are the vendor's own; historical slip is not modelled yet (planned: calibrated ranges from past deliveries).
- The benchmark is synthetic. Real bids are messier, which is why every uncertain item is routed to a human.

## Repo map

```
bidproof/            core package
  agents/            spec, bid, compliance, skeptic (LLM) · leveling, delivery, clarify, award (code)
  verify.py          proof-carrying quote checker
  schema.py          shared data formats
  pipeline.py        end-to-end orchestration
  mcp_server.py      MCP tools for Amber
  llm.py             provider-agnostic client, logging, cost, cache, throttling
app.py               Streamlit UI
samples/             synthetic demo package + generator
eval/                benchmark generator, scorer, scorecard
tests/               unit tests for deterministic logic
```

Team: Shrestha Khatri, Anurag Desai and Tanya Menghani (IIT Bombay), Students division.
