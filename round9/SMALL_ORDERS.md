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
4. `cap_sep`: the cap's extra depth (beyond 40 bps) is charged to its own budget (`small_frac` x PnL + `small_per_k` per
   interval; the cap is off while that is spent), not to the flow-loss budget that sets lam.
5. `cap_last` / `cap_qty` (for field H): limits are in units, and a cheap order is not small in units. `cap_last` lets the
   cap-funded quotes (deeper than 40 bps) take limit room only after every other quote in the best-first pass; `cap_qty`
   gives the cap only to orders of at most that many units (R9 sizes are 2 / 4 / 10, a third each).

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
  that directly (pool_c4s). [Field G: not needed; the pooled learner with the cap gets most of the gain, see below.]
- **The adaptive cap is worse than a fixed one** in both fields: it cuts the cap once we lead in fills, while live the
  orders leader made 7.2k a session (R7), far above any rival in our fields.
- The first block's large PnL gains (+26k / +18k) did not repeat; they were the book's random place in the batch.

Field G (`round9/fields/bt9_g.json`, fresh seeds 976000..): raj_v3, sz_c4s, sz_c3s, sz_c6s, pool_c4s (cap 4 + own budget
with the pooled learner), sz_c4s_wide (own budget 15 % of PnL + 20 per interval), harsh_v2, v2_qpos.

### Field G, 6 sessions (2026-12-02; seeds 976000-976005; `round9/results/bt9_g_*`)

Every session healthy (rc 0; no breaches, halts, stops or rejections for our bots; reaction p50 ~280-300 ms). Session
976003 was cut by a container restart; it was moved to `out/bt9_g_excluded/` and seeds 976003-976005 were re-run.
Paired vs raj_v3, per session:

| variant | dPnL | t | ahead | d orders | t | d notional | t | live-table points (d vs raj_v3) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sz_c3s (cap 3, own budget) | -8.4k | -0.9 | 2/6 | +748 | +1.6 | -1.3M | -1.0 | 3,678 (-14) |
| sz_c4s (cap 4, own budget) | -4.5k | -0.4 | 3/6 | +2,140 | +4.0 | -0.8M | -0.5 | 3,830 (+138) |
| sz_c6s (cap 6, own budget) | -15.3k | -2.0 | 1/6 | +3,320 | +4.7 | -1.2M | -0.6 | 3,703 (+11) |
| pool_c4s (cap 4, pooled learner) | -5.6k | -0.7 | 2/6 | +1,778 | +4.1 | -0.7M | -0.5 | 3,795 (+103) |
| sz_c4s_wide (budget 15 % + 20) | -7.4k | -1.0 | 3/6 | +2,284 | +3.7 | -1.5M | -1.1 | 3,776 (+85) |
| harsh_v2 | -16.7k | -2.7 | 1/6 | +108 | +0.2 | +1.8M | +0.8 | -134 |
| v2_qpos | -21.5k | -2.0 | 1/6 | +158 | +0.5 | +4.0M | +4.0 | -166 |

PS points in this field (23 teams): sz_c4s 1st (4,182, P(1st) 0.41), raj_v3 2nd (4,074, 0.20), pool_c4s 3rd (3,975).

Fills per session by notional bucket (p50 edge vs the screen, bps):

| bucket | winner edge p10 / p50 | raj_v3 | sz_c3s | sz_c4s | sz_c6s | pool_c4s | sz_c4s_wide |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| <= 678 | -218 / -87 | 138 (-46) | 1,214 (-94) | 2,513 (-114) | 2,902 (-119) | 2,057 (-95) | 2,648 (-112) |
| <= 1,682 | -66 / -44 | 924 (-46) | 856 (-45) | 1,152 (-50) | 2,489 (-58) | 1,201 (-50) | 1,220 (-50) |
| <= 4,823 | -56 / -39 | 1,558 (-42) | 1,408 (-42) | 1,277 (-42) | 916 (-40) | 1,249 (-42) | 1,258 (-42) |
| larger | -54 / -24 | 1,121 (-37) | 1,010 (-37) | 939 (-36) | 755 (-31) | 1,013 (-37) | 900 (-37) |

Fills above 1,682 notional, paired vs raj_v3 per session (`bt9_g_large_pair.txt`): sz_c3s -261 (t -1.1), sz_c4s -463
(t -1.7), sz_c6s -1,008 (t -3.7), pool_c4s -417 (t -2.2), sz_c4s_wide -522 (t -1.8); harsh_v2 +143 (t +0.3).

What field G adds (18 sessions over E-G):
- **Cap 4 with its own budget is still the best variant**: +2,140 orders (t +4.0), PnL and notional within noise, +138 on
  the live table, 1st on PS points in this field. Across F and G: +3,766 and +2,140 orders a session.
- **Cap 3 is too shallow and cap 6 too deep.** Cap 3 buys only +748 orders; cap 6 buys +3,320 but costs 15k PnL (t -2.0)
  and 1,008 large orders a session. Small orders clear at -87 bps median here (E, F: -63) because sz_c6s bids deeper,
  so our own variants raise the price for each other; the live field is likely cheaper.
- **The pooled learner works with the cap.** pool_c4s gets 83 % of sz_c4s's extra orders (-361 vs sz_c4s, t -0.8): it
  quotes small orders less deep (-95 vs -114 bps median) and fills fewer of them. The per-size learner is kept (more
  orders, same PnL), but it is not essential.
- **A wider cap budget adds nothing** (sz_c4s_wide vs sz_c4s: +144 orders, t +0.5).
- **The large-order loss comes from the cap's depth**, not from the learner or the shared budget: it grows with the cap
  (cap 3: -261, cap 4: -463, cap 6: -1,008) and the pooled learner has it too. sz_c4s's small fills (3 sessions): 1,502
  size 2, 797 size 4, 178 size 10 a session.

Field H (`round9/fields/bt9_h.json`, fresh seeds 977000..) tests the limit-room fixes:
- raj_v3 and sz_c4s;
- sz_c4s_last (+ `cap_last`);
- sz_c4s_q4 (+ `cap_qty` 4: no cap for size 10);
- sz_c4s_q2 (+ `cap_qty` 2: cap for size 2 only);
- sz_c6s_q4l (cap 6 + `cap_qty` 4 + `cap_last`: can the deeper cap pay once it stops crowding out large orders?);
- harsh_v2 and v2_qpos, plus the same fillers.

The rebuilt file passed the twin check: with the new options off, 0 differences from raj_v3 over 32 book, 415 quote and
357 hedge calls; with cap 4 + `cap_sep` + `cap_last` + `cap_qty` 2 it ran the 30-interval demo with no errors.

### Field H, 6 sessions (2026-12-02; seeds 977000-977005; `round9/results/bt9_h_*`)

Every session healthy (rc 0; no breaches, halts, stops or rejections for our bots; reaction p50 ~280-290 ms). Paired vs
raj_v3, per session:

| variant | dPnL | t | ahead | d orders | t | d notional | t | live-table points (d vs raj_v3) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sz_c4s | +12.3k | +2.0 | 5/6 | +2,507 | +5.4 | +2.0M | +1.9 | 4,132 (+440) |
| sz_c4s_last (+ `cap_last`) | -2.4k | -0.4 | 3/6 | +2,113 | +8.2 | +0.1M | +0.1 | 3,888 (+197) |
| sz_c4s_q4 (cap only for <= 4 units) | +2.0k | +0.2 | 3/6 | +2,538 | +4.3 | +2.8M | +1.2 | 3,945 (+254) |
| sz_c4s_q2 (cap only for 2 units) | +10.1k | +1.3 | 4/6 | +2,323 | +3.2 | +3.1M | +1.3 | 4,041 (+349) |
| sz_c6s_q4l (cap 6, <= 4 units, last) | +3.4k | +0.8 | 4/6 | +3,251 | +7.2 | +1.1M | +0.8 | 3,946 (+255) |
| harsh_v2 | -3.7k | -0.4 | 2/6 | +1,034 | +2.1 | +4.3M | +3.0 | +190 |
| v2_qpos | -9.3k | -1.8 | 2/6 | +1,476 | +3.9 | +9.0M | +6.0 | +238 |

PS points in this field: sz_c4s 1st (4,395, P(1st) 0.41), sz_c4s_q2 2nd (4,275), sz_c6s_q4l 3rd, sz_c4s_q4 4th,
raj_v3 8th (2,701).

Fills above 1,682 notional, paired vs raj_v3 (`bt9_h_large_pair.txt`): sz_c4s +20 (t +0.1), sz_c4s_last -192 (t -0.8),
sz_c4s_q4 +197 (t +0.6), sz_c4s_q2 +296 (t +1.1), sz_c6s_q4l -500 (t -2.2).

What field H says:
- **The limit-room fixes do not beat plain sz_c4s.** `cap_last` is worse on every axis. `cap_qty` keeps more large orders
  (after 3 sessions q4 was ahead), but over 6 sessions sz_c4s has the best PnL, points and live table. In this field
  sz_c4s lost no large orders (+20), so field G's -463 was at least partly noise.
- A deeper cap restricted to small quantities (sz_c6s_q4l) still loses large orders (-500, t -2.2) and trails sz_c4s.

### sz_c4s vs raj_v3 pooled (`round9/results/sz_c4s_pooled_efgh.txt`, `round9/analysis/pool_pair_c4s.py`)

| sessions | dPnL (t) | d orders (t), sessions ahead | d notional (t) |
| --- | ---: | ---: | ---: |
| F + G + H, 18 (cap 4 + own budget) | +4.0k (+0.7) | +2,804 (+6.8), 18/18 | +0.7M (+0.7) |
| + E, 24 (E: cap 4 without own budget) | +2.3k (+0.5) | +2,785 (+8.2), 24/24 | +0.3M (+0.4) |

sz_c4s was 1st on PS points in fields F, G and H. Orders: +75 % over raj_v3 (2,870-3,741 a session), every session;
PnL and notional unchanged within noise.

### Candidate: `round9/strategies/raj_r9_small_c4s.py`

`python3 round9/strategies/make_small.py --c4s` builds it: raj_r9_small.py with sz_c4s's settings (cost_cap 4,
cap_sep) as the constructor defaults (the live runner calls `Dealer()` without parameters); the diff to raj_r9_small.py
is those two defaults and the header comment.
- Pre-flight (`r9/r9_demo.py --check-only`, Python 3.12, numpy 2.3.5): passed, 226 warnings about quotes through the
  market (raj_v3: the same 226).
- `--rfq-mode zero`, 6 intervals: clean.
- `--rfq-mode max`, 6 intervals: clean; PnL -6.5k (raj_v3 in the same run: -5.8k; in 6 intervals the book has no time to
  pay). 6 exchange legs refused for LIMIT (raj_v3: 0): with 300 RFQs every interval the extra small fills bring a few
  positions near their interval limits, so some book / hedge legs are refused. A refused leg does not trade and costs
  nothing; no breaches or halts. In fields E-H (24 real-time sessions) no bot of ours had a rejection.

### Field I: our seat alone (fresh seeds 978000..; `round9/fields/bt9_ia.json`, `bt9_ib.json`)

In fields E-H our variants compete with each other for small orders. Live there is one bot of ours, so field I runs two
fields on the same seeds that differ only in our seat: raj_v3 (ia) or the c4s candidate file (ib), against harsh_v2,
v2_qpos, qpos, harsh_v1, best_r9, fade, raj_skew30 and the same fillers. Paired by seed.

**Block 1 (seeds 978000-978002; `round9/results/bt9_i_pair.txt`, `bt9_ia_report.txt`, `bt9_ib_report.txt`):**

| per session, paired by seed | raj_v3 seat (ia) | c4s seat (ib) | d | t | ahead |
| --- | ---: | ---: | ---: | ---: | ---: |
| PnL | 138.6k | 124.5k | -14.1k | -2.9 | 0/3 |
| customer orders | 4,148 | 9,781 | +5,633 | +7.5 | 3/3 |
| customer notional | 21.8M | 19.7M | -2.1M | -2.2 | 0/3 |

- Field points: raj_v3 3,957.9 (3rd), c4s 4,099.7 (3rd). Live-like grid mean: +50 vs raj_v3 (ratios PnL 0.898,
  notional 0.904, orders 2.358).
- Alone in the field, the small orders come with less notional (in fields E-H: +0.7M) and less PnL (E-H pooled: +2.3k,
  t +0.5; Kalp's team field: +10.5k, t +2.1).
- The customer side does not explain the PnL gap. Edge cost (slip + premium vs the impact-free fair) is about the same
  in currency: 60.4k vs 59.3k a session, for 2.4x the orders. The 6-interval markouts net to about -0.6k. So the gap
  sits in the exchange / book side, whose path changes with the inventory. With 3 seeds, that is mostly noise.
- The rivals' PnL moves by 4-35k a session between the two runs on the same seeds (mean |d|), so the solo field is
  chaotic too. Three seeds do not decide this. Next I blocks: seeds 978003+, after field J.

**Where the large orders go (block 1, `round9/analysis/flow_size_diag.py` and fills by session quarter):**

| our fills a session | Q1 <= 678 | Q2 <= 1,682 | Q3 <= 4,823 | Q4 larger |
| --- | ---: | ---: | ---: | ---: |
| raj_v3 seat | 854 (p50 -50 bps) | 1,037 (-48) | 1,217 (-43) | 1,040 (-37) |
| c4s seat | 6,433 (-74) | 1,774 (-51) | 888 (-44) | 686 (-37) |

| Q3 + Q4 fills, by 100 intervals | 1-100 | 101-200 | 201-300 | 301-400 |
| --- | ---: | ---: | ---: | ---: |
| raj_v3 seat | 653 | 798 | 417 | 391 |
| c4s seat | 592 | 325 | 322 | 335 |

- c4s fills at the same edges as raj_v3 on mid and large orders, and keeps pace for the first 100 intervals, then fills about
  half as many. A limit-room squeeze would show from the start; a budget squeeze shows once the spending builds up.
- `cap_sep` moves only the depth beyond 40 bps to the small budget. The 40 bps base (plus alpha) of every one of the ~6,400
  small fills a session (~7k more than raj_v3's small fills) is still charged to the shared budget that sets lam.
- New option `sep_all` (make_small.py; off by default, so the c4s file's decisions are unchanged): with `cap_sep`, a
  cap-funded fill's whole cost goes to the small budget. Its budget is raised so the small orders keep their volume
  (small_frac 0.12, small_per_k 15).
- Field I_c (`round9/fields/bt9_ic.json`): the same solo field and seeds, our seat = c4s + sep_all, paired with I_a and I_b.

**Field I_c (c4s + `sep_all`, small_frac 0.12, small_per_k 15; seeds 978000-978002; `round9/results/bt9_ic_pair.txt`,
`bt9_ic_report.txt`).** Healthy (rc 0, no breaches / halts / stops; reaction p50 339 ms as for the other raj-family seats).

| per session, paired by seed | vs raj_v3 (I_a) | t | vs c4s (I_b) | t |
| --- | ---: | ---: | ---: | ---: |
| PnL (c4s_sa 139.1k) | +0.5k | +0.1 | +14.7k | +2.2 (3/3 ahead) |
| customer orders (9,586) | +5,438 | +11.9 | -194 | -0.4 |
| customer notional (22.4M) | +0.6M | +0.7 | +2.7M | +6.2 (3/3 ahead) |
| live-like grid mean | +276 | | +242 | |

Fills a session by size and by 100-interval block (`round9/analysis/fills_by_quarter.py`):

| seat | Q1 <= 678 | Q2 <= 1,682 | Q3 <= 4,823 | Q4 larger | Q3 + Q4, int 1-100 | 101-200 | 201-300 | 301-400 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| raj_v3 (I_a) | 852 | 1,037 | 1,221 | 1,038 | 653 | 798 | 417 | 391 |
| c4s (I_b) | 6,432 | 1,774 | 889 | 686 | 592 | 325 | 323 | 335 |
| c4s_sa (I_c) | 5,883 | 1,731 | 1,103 | 870 | 525 | 723 | 344 | 381 |

- `sep_all` removes the budget squeeze: mid + large fills in intervals 101-200 come back from 325 to 723 (raj_v3 798), and
  c4s_sa keeps 92 % of c4s's small fills. Total Q3 + Q4 fills: raj_v3 2,259, c4s 1,575, c4s_sa 1,973.
- Alone in the field, c4s_sa matches raj_v3's PnL and notional with 2.3x its orders, where c4s gave up 14k and 2.1M.
- The rivals' PnL moves by 10-32k a session between runs on the same seeds, so three seeds are a direction, not a decision.
- Next: c4s_sa and c4s_fix35_sa in the crowded team field (field J2 = field J with c4s_lf20 / c4s_lean, both clearly behind
  in J block 1, replaced by the two `sep_all` seats; seeds 979003-979005; `round9/TEAM_BOTS.md`).
