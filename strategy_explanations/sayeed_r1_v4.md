# sayeed_r1_v4 (Round 1 pick)

| | |
| --- | --- |
| File | `strategies/sayeed_r1_v4.py` |
| Based on | `sayeed_v3.py` (v2 plus cost model and scale-free units; on demo products it behaves like v2) |
| Change | **Selective, calibrated pre-hedging** (`prehedge_min_p=0.6`) |
| Evidence | `eval/ROUND_EVAL.md` |

## Why

In the real round every team trades in the same session, so with 15–20 dealers our chance of winning any one RFQ is usually low.

v3 pre-hedged every quoted order in proportion to its predicted win probability P. That costs fees on about q·P·(1 + 2(1−P)) of turnover to remove q²·P² of variance:
- **P high:** the trade is worth it.
- **P low:** it mostly trades fills we never get, then pays to undo them.
- **The learner over-predicts P in crowded fields**, which made it worse.

## What changed

- `calib` = (wins + 2) / (predicted wins + 2), over the orders actually pre-hedged, capped at 1.
- An order is pre-hedged, with size calib·P·q, only if calib·P ≥ `prehedge_min_p` (0.6).
- The quote's risk charge uses P(1−P) for those orders, and P for orders that won't be pre-hedged.
- **Thin field** (we win most RFQs): it behaves like v3.
- **Crowded field:** pre-hedging mostly switches itself off.

## Evidence

The final test had one candidate at a time vs the same 14 stand-ins (10 teammate bots and 4 example dealers), on 120 fresh price windows used for nothing else.

| | 3 RFQs/interval | 36 RFQs/interval |
|---|---|---|
| Expected points (rank of 15) | 155 (3rd; tied on PnL with v3 / pre-hedge off, ±0.9) | **188 (1st)**, P(1st) 87% |
| Avg PnL | +8.37 | **+15.37** (v3 +12.77, pre-hedge off +9.83) |
| Orders / session | 12.5 (teammate bots ≈ 2) | 84 (teammate bots ≈ 30) |

Other checks:
- **Thin field** (vs 2 example dealers, 36 sessions per file): training 11.54 (std 3.7), holdout 7.33 (std 5.2). That's the same as v3; with pre-hedge off the std is 16–18.
- **Pre-flight** (`demo/run_demo.py`): full session, +8.66, rank 1 of 3, 0 rejections, 0 late messages.
- **Live, 5 s intervals, 36 RFQs, 15 dealers, 10 sessions:** 1st (174 points, +18.0), no errors.

## Known risk

At 36 RFQs every bot's session PnL swings by about ±40. If a round had only about 10 sessions at that load, P(round average ≤ 0) is about 10% for v4 (v3 15%, kalp_v4 14%, raj_v4 30%). Reducing high-load variance is the next work item.
