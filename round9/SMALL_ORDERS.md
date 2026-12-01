# Round 9: cheap orders points from small customer orders (2026-12-01, branch `raj_r9`)

Baseline: raj_v3 (`round9/final_submission/3089_round9.py`). New bot: `round9/strategies/raj_r9_small.py`, built by
`round9/strategies/make_small.py` from the baseline. With `size_learn=False, cost_cap=0` its decisions are the
baseline's. The check: a twin wrapper fed both bots the same callbacks, with one frozen clock per callback, in a 30-interval
kit demo; 32 book, 412 quote and 356 hedge outputs were identical. quote() takes the same ~1.1 ms with the deeper grid.
The kit pre-flight passed, with the same 226 warnings as raj_v3.

## 1. The finding (team analysis of R8, checked here)

- **Orders points count fills, not size.** Half of the flow points (P/2 = 1,250 in R9) rank the number of filled RFQs.
- **Small orders are cheap.** R9 kit (`r9_rfqs.csv` x the screen at the interval open, 44,104 RFQs):

| smallest | notional up to | share of all customer notional |
| --- | ---: | ---: |
| 10 % | 295 | 0.30 % |
| 25 % | 678 | 1.44 % |
| 50 % | 1,682 | 5.99 % |
| 75 % | 4,823 | 17.5 % |

  Sizes are 2 / 4 / 10 in equal shares; price drives notional (screens 26 to 28,000). Paying 100 bps on a 300 order costs 3.
- **raj_v3 cannot pay for them.** Its edge grid stops 40 bps through its fair (`GRID = np.arange(-40, 26)`). Its points
  bonus is lam x (6 bps + 6 currency / notional), and lam saturates at 20 while flow costs less than its budget, so the
  -40 bps floor is the binding control on nearly every order. Raising `order_bonus` changes nothing (field C: raj_ob10).
- **The live field pays far more on small orders.** Live R7 (`round8/analysis/live/summary_r7/rfq_market.csv`), the
  winning edge vs fair by size:

| customers | size 2: p50 / p10 | size 4: p50 / p10 | size 10: p50 / p10 |
| --- | --- | --- | --- |
| dumb | -57 / -139 | -44 / -99 | -33 / -75 |
| normal | -50 / -131 | -36 / -91 | -24 / -66 |
| smart | -44 / -125 | -28 / -83 | -16 / -57 |

- **The learner pools sizes.** raj_v3's P(win) curve is one per customer, but the clearing edge depends strongly on size,
  so it is too shallow on small orders and too deep on large ones.
- **Our backtest fields hid it.** Field B, 4 sessions (`round9/analysis/flow_size_diag.py`; edges vs the screen):

| bucket | RFQs / session | filled | winner edge p10 / p50 / p90 | raj_v3 fills / session | cost of a fill (p50 / p90) |
| --- | ---: | ---: | --- | ---: | --- |
| <= 678 | 14,900 | 100 % | -63 / -45 / -38 | 921 | 1.58 / 2.88 |
| <= 1,682 | 14,927 | 98 % | -58 / -41 / -20 | 1,186 | 4.34 / 7.08 |
| <= 4,823 | 15,346 | 94 % | -57 / -38 / -7 | 1,334 | 8.86 / 17.80 |
| larger | 15,370 | 78 % | -57 / -27 / +3 | 996 | 22.71 / 96.68 |

  The kalp crowd bots take most small orders (crowd3 ~1,950 a session). Our own candidates all share the -40 bps floor.

What an order is worth (live R7 table, our row): +3.3k orders a session would have moved us from 5th to 1st on orders,
+397 points, about 0.12 points per order a session. One PnL rank near ours is ~150 points for ~5k a session, about 0.03
points per currency. So an order is worth up to ~4 currency, and a small order costs ~2-3 to win.

## 2. The bot (`raj_r9_small.py`)

1. `size_learn`: one rival curve per (customer, notional bucket); buckets at 700 / 1,700 / 4,800 (the kit's quartiles).
2. `cost_cap`: per RFQ, the deepest edge allowed is max(40 bps, cost_cap / notional) through fair (grid now to -250 bps):
   at most `cost_cap` currency paid away on one order. Orders above cost_cap / 40 bps keep the -40 bps floor.
3. `cap_adapt`: the cap follows our standing in fills against the best plausibly eligible rival (every customer result
   names its winner; `_adapt` already keeps this table). It rises 3 % an interval while we do not lead by `lead_margin`
   (15 %), falls with a 30 % lead, within [0.5, 6].

## 3. Tests (real-time backtester only)

Field E (`round9/fields/bt9_e.json`):
- **Base and rivals:** raj_v3, harsh_v2, v2_qpos.
- **Small-order variants:**
  - `sz_learn` (learner only);
  - `sz_c2` (learner + cap 2);
  - `sz_c4` (learner + cap 4);
  - `sz_dyn` (learner + adaptive cap from 2).
- **Fade:** fade_agg (the fade from `NEW_METHOD.md`).
- **Fillers:** the 6 crowd bots and 9 impact dealers.

The small-order variants compete with each other and with the crowd for the same small orders, which is closer to the
live field than a field where everyone stops at -40 bps.
