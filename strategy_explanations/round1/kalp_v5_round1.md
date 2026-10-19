# kalp_v5_round1.py

| | |
| --- | --- |
| File | `strategies/round1/kalp_v5_round1.py` |
| Based on | `kalp_v4_round1.py` (no explanation file; see the docstring there and [kalp_v3_round1.md](kalp_v3_round1.md)) |
| Status | **Kalp current best**, candidate for submission |
| Owner | Kalp |
| Created | 2026-10-19 |
| Round | Round 1 (demo data: A settles at its last price, B at `2*A`) |

## In one paragraph

kalp_v4 with three small changes that each save fees or avoid pointless inventory pressure: exchange
trades are netted per product before sending, the inventory skew ignores a basket position the arbitrage
holds on purpose, and an over-limit basket is trimmed back to its cap instead of 0.7 x cap. Together they
add about +0.5 to +0.65 PnL per session on the demo and holdout data and are neutral against tight
competition. Everything else (quoting, win model, hedging, hedge credit, breach guard) is v4 unchanged.

## Changes from the previous version

| # | Change | Switch | Why | Evidence |
| --- | --- | --- | --- | --- |
| 1 | **Trade netting.** The hedge's trade list is summed per product and one ticket per product is sent. | `net_trades=True` | The formula step and the cheap-leg step can order a BUY and a SELL of the same product in one pass; each leg pays a fee for no net change. | Demo: +12.78 -> +13.06 (+0.29), fees 6.78 -> 6.49. |
| 2 | **Arbitrage-aware skew.** The skew uses net unhedged exposure for a base product (own position if it is past 90% of its limit) and `position - arb target` for a formula product. | `arb_aware_skew=True` | A basket position held on purpose is hedged; skewing quotes against it makes us give edge away to unwind a trade we want. Idea from `hem_round1_v3.py`. | Alone: +0.28 (demo), +0.54 (holdout), -0.11 (tight). Worst session improves (demo -28 -> -23, holdout -57 -> -42). |
| 3 | **Trim to cap.** A basket beyond `limit_soft` x cap is trimmed to the cap. | `trim_to_cap=True` | Trimming to 0.7 x cap sells 30% of the cap, which the arbitrage then rebuys: churn and fees. Idea from `hem_round1_v3.py`. | Alone: +0.02 (demo), +0.11 (holdout), +0.12 (tight). Tiny, never negative. |
| - | `arb_vol`: scale the arbitrage entry gap by realized volatility | `arb_vol=False` | Tested and rejected; left in the file, off. | -0.3 to -0.9 in every clamp tried; see [experiments_log.md](../experiments_log.md#24-kalp-v4---v5-ideas-from-hem_round1_v3py-netting-volatility). |

The effects of 2 and 3 are small, so the case for keeping them is the combination: it is at least as good
as v5 with netting only on every field tested.

## Results

All with `tools/fast_test.py` (in-memory simulator, 500 sessions per cell: 20 seeds x 25 start rows
0-960:40, 12 intervals, 3 RFQs per interval unless stated, two example opponents). Mean PnL. The
standard error of a mean is about 0.55-0.65; paired differences between variants are tighter.

| Setting | Demo (seeds 1-20) | Holdout (seeds 21-40) | Tight (0.01-0.06 edges, 10 RFQs, seeds 21-40) |
| --- | --- | --- | --- |
| v4 | 12.78 | - | - |
| v5 with netting only | 13.06 | 8.09 | 11.52 |
| + arb-aware skew only | 13.35 | 8.63 | 11.41 |
| + trim to cap only | 13.09 | 8.20 | 11.63 |
| **v5 (all three)** | **13.56** | **8.74** | **11.53** |

Orders won are unchanged (about 13.0 per session on the demo). Penalties are 0.

Not run: 5 s real-time intervals, mirror opponents, a no-formula round, or a paired comparison through
`tools/compare.py` (the fast simulator reports means only).

## Known weaknesses and risks

- The gains are small relative to the noise; the case for each switch is consistency, not size.
- Arb-aware skew alone was slightly negative (-0.11, within noise) against tight competition.
- Netting changes how many tickets are sent per pass. The reducing-trades-first ordering is kept, but the
  exchange's behaviour with fewer, larger tickets was only checked in the simulator.
- All v4 caveats apply (see the v3 explanation).

## Before submitting

- [ ] Paste the round's `settlement_rules.csv` into `SETTLEMENT_RULES`.
- [ ] Check the round's limits and fees against what was tested (demo: A 50/50, B 25/25, fees 0.01 and 0.02).
- [x] `python demo/run_demo.py --bot strategies/round1/kalp_v5_round1.py --check-only` passes.
- [ ] Rename the submitted copy `<team>_round1.py`.

## Revision notes

- 2026-10-19: created from v4; netting, arbitrage-aware skew and trim-to-cap adopted.
