# BidProof benchmark scorecard

8 synthetic packages, 24 bids, planted errors (see eval/make_benchmark.py).

| Metric | Result |
|---|---|
| Scope gaps found (exclusions + unmentioned) | precision 1.0, recall 0.977 |
| Compliance issues found (deviations + conflicts) | precision 1.0, recall 1.0 |
| Datasheet conflicts caught (bid says X, datasheet says Y) | 6/6 |
| Accuracy when it answers without a review flag | 1.0 |
| Confident wrong answers | 0 of 83 decisions |
| Handed to a human (abstention rate) | 0.0 |
| Delivery status accuracy | 1.0 |
| True cost within 0.5% | 1.0 |
| Avg cost / time per package (3 bids) | $0.045 / 221.1 s |

## Calibration

| Confidence band | Decisions | Accuracy |
|---|---|---|
| 0.00-0.50 | 0 | None |
| 0.50-0.70 | 0 | None |
| 0.70-0.85 | 0 | None |
| 0.85-1.00 | 83 | 1.0 |

## Every error (nothing hidden)

- pkg06 Hartwell Switchgear Co. (fictional): missed scope gap training (silent)