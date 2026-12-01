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

### Field F, 3 sessions (2026-12-01; seeds 975000-975002)

Every session healthy (rc 0; no breaches, halts, stops or rejections for our bots; reaction p50 ~290-300 ms). Paired vs
raj_v3, per session:

| variant | dPnL | t | ahead | d orders | t | d notional | t | live-table points (d vs raj_v3) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sz_learn | +9.1k | +4.2 | 3/3 | +204 | +0.5 | -0.0M | -0.0 | 3,770 (+79) |
| sz_c2s (cap 2, own budget) | +25.8k | +3.9 | 3/3 | +2,101 | +6.1 | +3.3M | +2.1 | 4,218 (+527) |
| sz_c4s (cap 4, own budget) | +17.7k | +1.0 | 2/3 | +5,704 | +9.5 | +5.5M | +2.6 | 4,344 (+653) |
| sz_dyns (adaptive, own budget) | +4.0k | +0.4 | 2/3 | +4,141 | +2.2 | +0.3M | +0.1 | 3,967 (+276) |
| fade | +32.1k | +1.3 | 2/3 | +440 | +2.1 | +2.4M | +2.1 | 4,115 (+423) |
| harsh_v2 | +2.9k | +0.3 | 2/3 | +337 | +0.5 | +2.0M | +0.8 | +58 |
| v2_qpos | +1.1k | +0.1 | 2/3 | +1,575 | +2.8 | +9.9M | +2.9 | +328 |

Fills per session by notional bucket (p50 edge vs the screen, bps):

| bucket | winner edge p10 / p50 | raj_v3 | sz_learn | sz_c2s | sz_c4s | sz_dyns |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| <= 678 | -185 / -71 | 131 (-47) | 218 (-48) | 1,580 (-84) | 4,868 (-95) | 3,300 (-107) |
| <= 1,682 | -64 / -43 | 691 (-47) | 782 (-46) | 926 (-46) | 1,572 (-50) | 2,125 (-57) |
| <= 4,823 | -57 / -38 | 1,159 (-43) | 1,201 (-42) | 1,484 (-42) | 1,250 (-40) | 947 (-42) |
| larger | -56 / -26 | 959 (-40) | 942 (-39) | 1,050 (-38) | 954 (-35) | 709 (-38) |

With its own budget the fixed cap keeps the large orders: sz_c2s and sz_c4s fill at least as many orders above 1,682 as
raj_v3 and sz_learn, and gain notional as well as orders. The adaptive cap still loses large orders (it lowers the cap
once we lead in fills, and its Q2 depth goes to -57 bps). The PnL gains are larger than the small-order cost could
explain in either direction, so they are mostly the book's random place in the batch; 3 more sessions are running.
