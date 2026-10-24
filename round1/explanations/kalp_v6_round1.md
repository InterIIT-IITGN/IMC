# kalp_v6_round1.py

| | |
| --- | --- |
| File | `round1/strategies/kalp_v6_round1.py` |
| Based on | [`kalp_v5_round1.py`](kalp_v5_round1.md) |
| Status | **Kalp current best for a crowded field**; candidate for submission |
| Owner | Kalp |
| Created | 2026-10-20 |
| Round | Round 1 (demo data: A settles at its last price, B at `2*A`); expects many tight rival dealers |

## In one paragraph

v5 with three default changes, no new logic: `win_bonus` 0.06 -> 0.15, a tighter starting guess of the rivals' winning markup (the 20-quantile prior from `sayeed_r1_v2.py`), and `prior_weight` 12 -> 6. In an arena with many tight rivals v5 wins few orders (about 7 to 12 per session) because its markups start too wide and its volume bonus is too small to justify undercutting. v6 wins 2 to 5 times as many and earns more PnL there. It gives up about 1.3 PnL against two weak rivals, which is the field v5's 0.06 was tuned on.

## Why

Looking at a dashboard arena where `sayeed_r1_v2` beat kalp_v5 (+28.7 vs +10.5 PnL, 65 vs 8 orders), its code differs in the learned prior (median winning markup about 0.03 instead of 0.065), the weight on that prior, and how much a win is worth (1.0 per order plus 0.4 per 1,000 notional, quoting below break-even when the session's PnL covers it). We tested the first two and a larger flat bonus on v5; those three together were the best setting. Quoting below break-even (`min_profit` -0.01) added nothing and was left out.

## Changes from the previous version

| # | Change | Why | Evidence |
| --- | --- | --- | --- |
| 1 | `win_bonus` 0.06 -> **0.15** | Winning is worth more when rivals are tight: it lets the quote undercut them. | 8-bot arena, 30 RFQs, seeds 11-20: bonus 0.15 alone 22.1 vs 15.3; with the prior 26.5. 0.2 and 0.3 win more orders (51.6, 69.9) but worst session falls to -75. |
| 2 | `PRIOR_THRESHOLDS` -> 20 quantiles 0.0064-0.1489 | v5's prior (0.033-0.149) assumes the demo's weak rivals; early quotes are too wide against tight ones. | Prior alone: 16.0 -> 18.8 PnL, orders 11 -> 30 (seeds 1-10). |
| 3 | `prior_weight` 12 -> **6** | Learning takes over from the prior sooner. | +1.1 PnL on top of the prior alone (seeds 1-10, 8-bot, 30 RFQs). |
| 4 | `on_market` wrapped in `try/except` | An exception there would disconnect the bot for the session, leaving positions to collect penalties. | Robustness only; pre-flight passes. |
| 5 | `trim_own_breach` (**on**) | A formula product was only trimmed past `limit_soft` (1.01) x its cap, so at limits of 100+ a 1-5 unit breach of its own limit was never fixed and was charged every interval. | Identical at demo limits; at 1000/500 limits penalties 1.86 -> 0 and 1.18 -> 0 per session. See [experiments log #28](../experiments_log.md#28-trim-a-formula-product-past-its-own-limit-trim_own_breach). |

## Results

`tools/fast_test.py`, v5 vs v6 run in the same field and the same sessions. Mean PnL (standard error) / orders won / worst session. The eight-bot field is v5 or v6 against `sayeed_r1_v2`, kalp_v4, raj_v4, raj_v3, round1_hem_v1, round1_hem_v2 and hem_round1_v3.

| Field | v5 | v6 |
| --- | --- | --- |
| 8 bots, `demo_data`, 30 RFQs, seeds 11-20 x 10 rows | 15.3 (1.1) / 11.8 / -8 | **26.5 (1.8)** / 39.5 / -29 (bonus 0.15, prior 6; run before the v6 file existed) |
| 8 bots, **fresh** `example_test_data.csv`, 30 RFQs, seeds 1-10 x 11 rows | 8.3 (1.8) / 7.3 / -67 | **12.9 (2.9)** / 37.6 / -74 |
| 8 bots, `demo_data`, 10 RFQs, seeds 21-30 x 10 rows | 13.9 (0.9) / 7.5 / -15 | **16.3 (1.5)** / 18.5 / -31 |
| 2 tight rivals (0.01-0.06), 10 RFQs, fresh data, seeds 1-20 x 21 rows | 7.7 (0.5) / 6.9 / -44 | **9.0 (0.8)** / 16.3 / -56 |
| 2 weak rivals (demo default), 3 RFQs, holdout, seeds 1-20 x 25 rows | **8.4 (0.6)** / 13.3 / -32 | 7.1 (0.5) / 11.6 / -35 |

Sayeed's PnL in the 8-bot fields falls when v6 replaces v5 (for example 8.6 -> 5.4 on the fresh data, 9.5 -> 6.1 at 10 RFQs), so v6 takes volume from the strongest rival rather than from nowhere.

## Known weaknesses and risks

- **Worst sessions are about twice as deep** in crowded fields (-15 -> -31, -67 -> -74): more volume means more risk from a single bad price path.
- **A small loss in a weak field:** -1.3 PnL against two weak rivals, within about two standard errors. If the real field turns out weak, v5 is slightly better.
- **Rivals react.** Results depend on the eight bots in the test field; 23 other teams will behave differently, and an aggressive bonus makes all of them respond.
- **The fresh-data result is one run** (110 sessions); the other fields used `demo_data`, which v5 itself was developed on.
- Bonuses above 0.15 (0.2 and 0.3) were not adopted: more orders and PnL in the test field, but the worst session fell to -75.

## Before submitting

- [ ] Paste the round's `settlement_rules.csv` into `SETTLEMENT_RULES`.
- [ ] Check the round's limits and fees against what was tested.
- [x] `python demo/run_demo.py --bot round1/strategies/kalp_v6_round1.py --check-only` passes.
- [ ] Rename the submitted copy `<team>_round1.py`.

## Revision notes

- 2026-10-20: created from v5; bonus 0.15, Sayeed-style prior, `prior_weight` 6.
- 2026-10-20: `on_market` guarded with `try/except`; `trim_own_breach` added and switched on.
