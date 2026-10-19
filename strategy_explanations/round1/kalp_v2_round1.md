# kalp_v2_round1.py

| | |
| --- | --- |
| File | `strategies/round1/kalp_v2_round1.py` |
| Based on | [`kalp_round1.py`](kalp_round1.md) |
| Status | superseded by [`kalp_v3_round1.py`](kalp_v3_round1.md) |
| Created | 2026-10-18, commit `2964188` |
| Round | Round 1 (demo data: A settles at its last price, B at `2*A`) |

## In one paragraph

The same engine as `kalp_round1.py` (settlement-aware fair value, learned markups, netted hedging, basket
arbitrage; read [that explanation](kalp_round1.md) first), with five small changes that win more customer
orders, let the arbitrage reach full size sooner without thrashing, stop it overrunning its hedge legs'
position limits, and make an error in `quote()` withdraw quotes instead of leaving stale ones live.
Against the same sessions it won more orders in every scenario we ran and earned more PnL in five of six.

## How it works

Unchanged from `kalp_round1.py`. See "How it works" there for the quoting model, the win-probability
learning, the hedging order and the callbacks. Only the five items below differ.

## Changes from the previous version

The diff against `kalp_round1.py` is exactly these five changes (checked with `diff`, no others):

| # | Change | Why | Evidence |
| --- | --- | --- | --- |
| 1 | `win_bonus` 0.0 -> **0.02** | Customer volume and orders filled are worth about half the competition points. A small bonus per unit won shifts the chosen markup tighter, trading a little margin per order for more orders. | Orders won +4 to +16 per session in all six scenarios (table below). |
| 2 | `arb_full` 0.25 -> **0.15** | The arbitrage position reaches full size at a smaller gap, so it captures more of the gap on average. | Included in the combined PnL gains below. Not tested in isolation. |
| 3 | `limit_soft` 0.85 -> **1.01** | At 0.85 the soft-limit trim sold down a position the arbitrage had just built, so it paid fees both ways. 1.01 effectively turns the trim off, because the arbitrage target never exceeds the limit. | Included in the combined PnL gains. Not tested in isolation. |
| 4 | Arbitrage size is **capped by the hedge legs' room**: `limit = min(limit, base_limit / abs(weight))` | The basket's two legs are separate positions with separate limits. With B at 25 and A at 30, a full B position (25) needs 50 A, which exceeds A's 30 and pays penalties every interval. The cap makes B's limit 15 in that case. | A limit set to 30: penalties **0.54 -> 0.00** per session (104 sessions). The patch note reported 19 -> 0 in its own longer sessions; we measured the direction and a much smaller size. |
| 5 | `quote()` error handler returns `{order_id: None}` for every order instead of `{}` | Returning `{}` changes nothing, so earlier prices stay live. After an error the bot should withdraw rather than keep quoting prices it can no longer vouch for. | Code review only; no test provokes an error. |

Where the patch note and our runs differ (so you know which numbers are ours): the note's table (200
simulated paths and two single real-engine runs) is **not reproduced here**; everything in the Results
section was measured by us with the protocol in [backtesting_protocol.md](../backtesting_protocol.md). The
note also reports testing `risk_aversion = 0.02` and rejecting it because it lowered orders won by about
18% for lower variance; that result is reported by the author and was not run by us.

## Parameters

Same as `kalp_round1.py` except:

| Parameter | v1 | v2 |
| --- | --- | --- |
| `win_bonus` | 0.0 | 0.02 |
| `arb_full` | 0.25 | 0.15 |
| `limit_soft` | 0.85 | 1.01 |

## Results

**Setup (all rows).** Paired comparison: the same sessions are run once with `kalp_round1.py` and once with
`kalp_v2_round1.py`, so seeds, price paths, RFQs and opponents are identical and the difference isolates the
change. 104 sessions per row (seeds 1-4 x start rows 0, 80, ..., 960 x both data files), 12 intervals of 1 s,
3 RFQs per interval unless stated, 2 example opponents. Differences are `v2 - v1`, mean +/- one standard
error of the paired differences.

| Scenario | PnL v1 | PnL v2 | PnL difference | Orders won v1 -> v2 | First place v1 -> v2 | Penalties v1 -> v2 |
| --- | --- | --- | --- | --- | --- | --- |
| Default opponents (0.03-0.20) | +10.4 | +12.5 | **+2.1 +/- 1.0** | 23.1 -> 27.5 | 63% -> 70% | 0 -> 0 |
| Tight opponents (0.01-0.06) | +6.7 | +9.7 | **+3.0 +/- 0.7** | 9.2 -> 14.2 | 53% -> 61% | 0 -> 0 |
| Very tight (0.005-0.02) | +5.8 | +10.1 | **+4.3 +/- 0.9** | 5.0 -> 9.1 | 42% -> 67% | 0 -> 0 |
| Tight, 10 RFQs per interval | +13.5 | +18.8 | **+5.3 +/- 1.8** | 39.8 -> 55.8 | 43% -> 60% | 0 -> 0 |
| Tight, 40 intervals | +19.0 | +26.8 | **+7.8 +/- 1.3** | 39.9 -> 56.1 | 60% -> 68% | 0 -> 0 |
| A limit 30 (B stays 25) | +9.9 | +9.6 | -0.3 +/- 0.9 (no change) | 22.7 -> 27.7 | 68% -> 64% | 0.54 -> 0.00 |

Reading it: orders won is the reliable gain. The PnL gain is a few points, 2 to 6 standard errors,
consistent in sign across scenarios, and grows with session length. With A limit 30 the arbitrage is
smaller, so PnL is unchanged.

## Known weaknesses and risks

Everything under "Known weaknesses" in [`kalp_round1.md`](kalp_round1.md) except the three that v2 fixed
(arbitrage thrash, hedge-leg limit overrun, stale quotes after an error). Still open:

- **Depends on the formula product.** Without a `B = 2*A`-style relationship, and against tight
  opponents, the bot earns about nothing (measured on v1: +0.1 PnL, about 2 orders per session). If Round 1
  has no formula product, test `win_bonus` at 0.04 and above against tight opponents before submitting.
- **Price-move risk before hedging is not capped**, so single sessions are noisy: standard deviation of
  roughly 15 PnL points for 12 intervals at 3 RFQs.
- **Prior fitted to the demo's opponents**; it adapts after a few intervals.
- **Tested only against the demo's example opponents and customers**, at 1 s intervals (the closing
  window then holds more ticks than at the real 5 s). Real competitors may behave differently.

## Before submitting

- [ ] Paste the round's `settlement_rules.csv` into `SETTLEMENT_RULES` (top of the file).
- [ ] Check the round's position limits and fees against what we tested (demo: A 50/50, B 25/25, fees
      0.01 and 0.02). The bot reads them live, but the arbitrage cap in change 4 depends on them.
- [ ] `python demo/run_demo.py --bot strategies/round1/kalp_v2_round1.py --check-only` passes.
- [ ] Rename the submitted copy `<team>_round1.py`.
- [ ] Update this file with what was submitted and the date.

## Revision notes

- 2026-10-18: created from a patch supplied by the owner; copied unchanged.
