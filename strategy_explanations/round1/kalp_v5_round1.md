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

kalp_v4 with two small changes that save fees: exchange trades are netted per product before sending, and
an over-limit basket is trimmed back to its cap instead of 0.7 x cap. A third change, arbitrage-aware
inventory skew, is in the file but **off**: it looked good at 3 RFQs per interval but at about 30 RFQs per
interval (the dashboard arena) it lowered the mean by 3 and deepened the worst session from -18 to -58. Everything else (quoting, win model, hedging, hedge credit, breach guard) is v4 unchanged.

## Changes from the previous version

| # | Change | Switch | Why | Evidence |
| --- | --- | --- | --- | --- |
| 1 | **Trade netting.** The hedge's trade list is summed per product and one ticket per product is sent. | `net_trades=True` | The formula step and the cheap-leg step can order a BUY and a SELL of the same product in one pass; each leg pays a fee for no net change. | Demo: +12.78 -> +13.06 (+0.29), fees 6.78 -> 6.49. |
| 2 | **Arbitrage-aware skew (REJECTED, off).** The skew uses net unhedged exposure for a base product (own position if it is past 90% of its limit) and `position - arb target` for a formula product. | `arb_aware_skew=False` | A basket position held on purpose is hedged; skewing quotes against it makes us give edge away to unwind a trade we want. Idea from `hem_round1_v3.py`. | At 3 RFQs alone: +0.28 (demo), +0.54 (holdout), -0.11 (tight). **At 30 RFQs per interval: mean 26.7 -> 23.5, worst session -18 -> -58**, because inventory is only skewed on its net unhedged part, so large flows are no longer leaned against. Found when a dashboard arena run showed v5 at -101 against v4's -58. |
| 3 | **Trim to cap.** A basket beyond `limit_soft` x cap is trimmed to the cap. | `trim_to_cap=True` | Trimming to 0.7 x cap sells 30% of the cap, which the arbitrage then rebuys: churn and fees. Idea from `hem_round1_v3.py`. | Alone: +0.02 (demo), +0.11 (holdout), +0.12 (tight). Tiny, never negative. |
| - | `arb_vol`: scale the arbitrage entry gap by realized volatility | `arb_vol=False` | Tested and rejected; left in the file, off. | -0.3 to -0.9 in every clamp tried; see [experiments_log.md](../experiments_log.md#24-kalp-v4---v5-ideas-from-hem_round1_v3py-netting-volatility). |

Change 3 is small but was never negative. Change 1 is exactly neutral at 30 RFQs.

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
| v5 with all three (superseded: arb-aware skew now off) | 13.56 | 8.74 | 11.53 |

Orders won are unchanged (about 13.0 per session on the demo). Penalties are 0.

### Heavy flow: about 30 RFQs per interval (like the dashboard arena)

4-bot arena in `tools/fast_test.py` (v5 vs v4, hem_round1_v3, round1_hem_v2), `--rfqs 30`, seeds 1-40 x start rows 0-960:100, first bot's parameters varied. Mean PnL / worst session:

| v5 setting | v5 PnL / min | v4 PnL / min (same run) |
| --- | --- | --- |
| all three on | 23.51 / -57.8 | 26.56 / -46.4 |
| netting off | 23.51 / -57.8 | 26.56 / -46.4 |
| **arb-aware skew off (shipped)** | **26.74 / -18.0** | 24.48 / -27.4 |
| trim to cap off | 23.37 / -57.4 | 26.51 / -29.0 |
| all three off | 26.17 / -18.0 | 24.38 / -27.4 |

Only the skew switch moves the tail. Shipped v5 at 3 RFQs (demo, 500 sessions): 12.31 vs v4 11.23 (paired fast run, seeds 1-20 x 25 rows).

Not run: 5 s real-time intervals, mirror opponents, a no-formula round, or a paired comparison through
`tools/compare.py` (the fast simulator reports means only).

## Known weaknesses and risks

- The gains are small relative to the noise; the case for each switch is consistency, not size.
- Test at the RFQ volume the round will use. The skew change passed three 3-RFQ checks and still failed at 30.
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
- 2026-10-19: arbitrage-aware skew switched off after a 30-RFQ arena showed a -58 worst session and -3 mean.
