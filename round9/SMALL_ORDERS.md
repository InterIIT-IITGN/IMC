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

### Field E, 6 sessions (2026-12-01; seeds 974000-974005; `round9/results/bt9_e_*`)

Every session healthy (rc 0; no breaches, halts, stops or rejections for our bots; reaction p50 ~290 ms for every
candidate). Paired vs raj_v3, per session:

| variant | dPnL | t | ahead | d orders | t | d notional | t | live-table points (d vs raj_v3) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sz_learn (learner only) | +6.9k | +0.7 | 3/6 | +854 | +3.1 | +2.0M | +1.6 | 3,836 (+145) |
| sz_c2 (learner + cap 2) | -17.0k | -3.4 | 1/6 | +842 | +2.8 | -1.7M | -1.7 | 3,552 (-140) |
| sz_c4 (learner + cap 4) | -3.0k | -0.4 | 3/6 | +2,726 | +4.4 | -0.8M | -0.6 | 3,871 (+180) |
| sz_dyn (adaptive cap from 2) | -2.1k | -0.4 | 3/6 | +3,905 | +8.4 | -0.3M | -0.4 | 3,933 (+242) |
| fade_agg | +5.7k | +1.1 | 4/6 | +814 | +3.3 | +4.8M | +19.8 | 3,881 (+190) |
| harsh_v2 | -10.1k | -1.4 | 1/6 | +28 | +0.1 | +1.7M | +1.8 | -73 |
| v2_qpos | -9.4k | -1.1 | 2/6 | +1,022 | +2.8 | +7.9M | +4.8 | +140 |

Fills per session by notional bucket (`flow_size_diag.py`; p50 edge vs the screen, bps):

| bucket | winner edge p10 / p50 | raj_v3 | sz_learn | sz_c2 | sz_c4 | sz_dyn |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| <= 678 | -164 / -64 | 211 (-48) | 347 (-48) | 1,484 (-78) | 3,435 (-97) | 3,454 (-106) |
| <= 1,682 | -64 / -43 | 796 (-46) | 1,060 (-45) | 700 (-47) | 994 (-51) | 2,162 (-57) |
| <= 4,823 | -56 / -37 | 1,270 (-42) | 1,666 (-40) | 1,112 (-43) | 827 (-42) | 863 (-41) |
| larger | -53 / -21 | 961 (-37) | 1,018 (-34) | 783 (-37) | 708 (-35) | 664 (-29) |

What it says:
- **The per-size learner helps on every axis.** sz_learn wins more orders in every bucket, and on the larger ones at a
  shallower median edge (-40 vs -42, -34 vs -37 bps): the pooled curve overpaid on large orders, as the analysis said.
  More orders (t +3.1) and more notional, PnL not worse.
- **The cap buys small orders and loses large ones.** With several capped bots competing, small orders clear at -64 bps
  median (field B: -45). Every capped variant fills fewer orders above 1,682 than sz_learn, and less notional than raj_v3.
  The cause is in the code: the cap's spending is charged to the same flow-loss budget that sets lam
  (`allowed = gate x (bonus_budget x k + lf x PnL)`; over it, lam x 0.7 every interval), so once small orders use up the
  budget, the bonus on large orders falls too.
- On the live table the adaptive cap scores best (+242): it buys +3.9k orders a session (t +8.4) for about 2k of PnL and
  no notional. The fixed cap 2 is the worst (-17k PnL, t -3.4; all its small-order fills together cost ~4k a session, so most of
  the gap is not the cap's own cost).

Next, field F (`round9/fields/bt9_f.json`): `cap_sep` charges the cap's extra depth (beyond 40 bps) to its own budget
(8 % of PnL + 10 per interval; the cap is off while it is spent), so the large orders keep their bonus. Candidates:
raj_v3, sz_learn, sz_c2s, sz_c4s, sz_dyns (the three cap variants with cap_sep), fade (the default from field C),
harsh_v2, v2_qpos.
The rebuilt file passed the twin check again: with the new options off, 0 differences from raj_v3 over 32 book, 411 quote
and 353 hedge calls; with cap 2 + cap_sep + cap_adapt it ran the 30-interval demo with no errors.
Field F block 1: seeds 975000-975002.

### Field F, 6 sessions (2026-12-01; seeds 975000-975005; `round9/results/bt9_f_*`)

Every session healthy (rc 0; no breaches, halts, stops or rejections for our bots; reaction p50 ~290-300 ms). Paired vs
raj_v3, per session:

| variant | dPnL | t | ahead | d orders | t | d notional | t | live-table points (d vs raj_v3) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sz_learn | -8.3k | -0.9 | 3/6 | -433 | -1.1 | -3.1M | -2.0 | 3,440 (-252) |
| sz_c2s (cap 2, own budget) | +6.3k | +0.6 | 4/6 | +1,339 | +2.2 | +0.4M | +0.2 | 3,856 (+165) |
| sz_c4s (cap 4, own budget) | +4.4k | +0.4 | 3/6 | +3,766 | +3.9 | +0.8M | +0.3 | 3,946 (+255) |
| sz_dyns (adaptive, own budget) | -4.0k | -0.6 | 2/6 | +3,488 | +3.7 | -1.2M | -1.0 | 3,853 (+162) |
| fade | +9.3k | +0.6 | 2/6 | -328 | -0.8 | -1.5M | -0.8 | 3,606 (-85) |
| harsh_v2 | -4.9k | -0.8 | 2/6 | +453 | +1.2 | +1.5M | +1.0 | +23 |
| v2_qpos | -15.0k | -1.5 | 2/6 | +978 | +2.5 | +7.5M | +3.8 | +60 |

Fills per session by notional bucket (p50 edge vs the screen, bps):

| bucket | winner edge p10 / p50 | raj_v3 | sz_learn | sz_c2s | sz_c4s | sz_dyns |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| <= 678 | -159 / -63 | 233 (-46) | 243 (-47) | 1,642 (-79) | 3,954 (-93) | 3,232 (-98) |
| <= 1,682 | -62 / -42 | 877 (-44) | 770 (-45) | 839 (-45) | 1,329 (-49) | 1,995 (-55) |
| <= 4,823 | -56 / -36 | 1,296 (-41) | 1,135 (-41) | 1,327 (-41) | 1,088 (-39) | 963 (-39) |
| larger | -54 / -20 | 1,014 (-36) | 838 (-37) | 952 (-36) | 816 (-31) | 718 (-32) |

What fields E and F say together (12 sessions):
- **The fixed cap with its own budget is the robust gain.** sz_c4s: +3,766 orders a session (t +3.9), notional and PnL
  unchanged within noise, +255 on the live table; sz_c2s: +1,339 orders, +165. In field E, without its own budget, the
  same cap lost notional (sz_c4 -0.8M) and scored +180.
- **The per-size learner alone does not hold up.** Field E: +854 orders (t +3.1), +2.0M; field F: -433 (t -1.1), -3.1M
  (t -2.0). Its large-order gains in field E were not repeated. It is still needed for the cap: with the pooled curve a
  small order looks won at the depth that wins a large one (~-60 bps) and would not be quoted deep enough. Field G tests
  that directly (pool_c4s).
- **The adaptive cap is worse than a fixed one** in both fields: it cuts the cap once we lead in fills, while live the
  orders leader made 7.2k a session (R7), far above any rival in our fields.
- The first block's large PnL gains (+26k / +18k) did not repeat; they were the book's random place in the batch.

Field G (`round9/fields/bt9_g.json`, fresh seeds 976000..): raj_v3, sz_c4s, sz_c3s, sz_c6s, pool_c4s (cap 4 + own budget
with the pooled learner), sz_c4s_wide (own budget 15 % of PnL + 20 per interval), harsh_v2, v2_qpos.
