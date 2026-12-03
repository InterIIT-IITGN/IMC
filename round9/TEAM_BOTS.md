# R9: what the teammates' bots do differently, and what to take

Our bots now have numbered names (2026-12-02): raj_v3 = the submission, raj_v4 = fade, raj_v5 = learn, raj_v6 = c4s,
raj_v7 = c4s_fix35, raj_v8 = c4s_sa, raj_v9 = c4s_fix35_sa, raj_v10 = raj_v8 + Hem's group relief and mid-order tilt,
raj_v11 = raj_v8 + group relief only, raj_v12 = raj_v6 + Hem's group relief and mid-order tilt. Standalone files and the full mapping:
`round9/raj_bots/README.md`. The tables below keep the seat names the runs used.

Source: Kalp's 12-session real-time team backtest (branch `kalp_r9`, commit 6c10af4, seeds 930000-930011,
`round9/results/bt9_team_report.txt` and `bt9_team_live_points.txt` there). Frozen copies of the bots are in
`round9/team_bots/` (`kalp_r9_core.py` is identical to `round9/strategies/kalp_r9_core.py`).

Per session, paired against raj_v3 on the same 12 sessions:

| bot | what it is | PnL | vs raj_v3 (t) | orders | notional | field points |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| own_base | Kalp's bot written from scratch (`kalp_own_r9.py`) | 81.8k | +5.3k (+0.8) | 5,931 | 24.6M | 3,790 |
| raj_c4s | our candidate `raj_r9_small_c4s.py` | 87.0k | +10.5k (+2.1) | 2,414 | 12.3M | 3,424 |
| own_sel | own_base, q_alpha 1.8, relief 4 | 69.2k | -7.3k (-0.9) | 6,990 | 29.2M | 3,181 |
| hem_v2 | raj_v3 + group relief + mid-size order tilt | 84.1k | +7.6k (+1.6) | 1,456 | 12.2M | 2,852 |
| own_flow | own_base, bigger flow budget | 62.0k | -14.5k (-2.2) | 6,933 | 28.3M | 2,760 |
| deepV | raj_v3 + deep-quote options | 80.1k | +3.6k (+0.9) | 3,745 | 13.7M | 2,741 |
| raj_learn | our per-size learner only (cost_cap 0) | 83.1k | +6.6k (+1.2) | 1,598 | 12.0M | 2,694 |
| pnl1 | raj_v3, loss_frac 0.1, flow_adapt off, book_gamma 2.5 | 115.1k | +38.5k (+5.0) | 581 | 5.0M | 2,670 |
| raj_fade | our fade bot | 81.3k | +4.8k (+0.7) | 1,463 | 12.9M | 2,500 |
| raj_v3 | the submission | 76.5k | | 1,370 | 11.2M | 1,226 |

On the live-like table (our row on the R7 live table, the other teams scaled by g; grid mean vs raj_v3): own_base
+544, raj_c4s +493, own_sel +445, deepV +353, hem_v2 +132, pnl1 -313.

## What each one does

**pnl1 (+38.5k PnL) is raj_v3 with three settings changed.** `kalp_r9_v1.py` is built from `raj_r9_v3.py` by text
patches (`make_kalp.py`). With pnl1's settings every added option is off, and the code makes raj_v3's decisions.
The gain is the flow budget:
- `_adapt` (raj_r9_v3.py:1268) raises `loss_frac` by 0.01 an interval, up to `lf_hi` 0.6, whenever ANY eligible
  rival is ahead of us on orders or notional. With own_* bots at 4-5x our orders it stays at 0.6. That lets flow
  cost up to ~48k a session, and the marginal flow it buys costs far more than the -40 bps floor: winner's curse
  against the flow-hungry rivals.
- pnl1 caps flow at 0.1 x PnL and gives up 6.2M notional and 790 orders for +38.5k (~62 bps per unit dropped).
  In our field B, a bigger budget (lf 0.5) cost 17k for +1.8M (~98 bps per extra unit).
- book_gamma 2.5 is not the cause: in field B it was -2.6k (t -0.3).
- Live R8 shows the same failure (Kalp's `live8_deep_12sessions.txt`). Our customer fills lost 43.9 bps of
  notional in total, -15 bps of it adverse alpha. 7882 lost only 8.5 bps on its fills.

**own_base (points leader): it pays for flow by the order and by notional, with no floor.**
- The quote value is `lam x (18 bps + 5 currency per order) + 1.3 x alpha + inventory relief`.
- The rival's edge is a ridge regression on a smooth size curve, customer class and signal. When we won, its edge
  is censored, and the regression accounts for that.
- Edges reach down to -600 bps. lam stays in [0.15, 4], and the budget is 30 % of profit plus 40 per interval.
- So small orders are bought cheaply, the same idea as our cost cap ($5 x lam an order against our $4), and the
  notional bonus buys large orders below our -40 floor.
- Its exchange side trades at the open, then in slices: up to 6 lots every 0.4 s from 0.3 s to 4.7 s into the
  interval. Live R8's leader 7882 did the same: many small trades through the interval. raj_v3 trades only at
  the open.

**Hem v1-v3: small add-ons to raj_v3, none significant.**
- v1: a capped quote bonus for fills that relieve a group near its limit (+3.8k, t +0.6).
- v2: v1 plus a per-order tilt for 400-1,600 notional RFQs in the signal's direction (+7.6k, t +1.6; orders +86).
- v3: v1 plus an exchange signal from pressure on sibling products (+2.0k, t +0.4).

**Harsh (latest R8 bots, ported: `round9/strategies/harsh_r9_v1.py`, `harsh_r9_v2.py`): nothing to take.**
- v2 is raj_v3 with a 1.3x flow budget. It trailed raj_v3 on PnL in every one of our R9 fields: A -20.9k,
  B -3.7k, C -12.6k, E -10.1k, F -4.9k, G -16.7k, H -3.7k, I(3) -39.1k. The extra flow did not win the points back.
- v1 adds intra-interval trades against the clean fair. It trailed by 36.1k in field A and 38.3k in field I. Harsh's own R8
  note says these trades need speed and eat limit room.
- His live-like points tool (`round8/harsh/live_points.py`) is what Kalp's live-like table uses.

**Possible free fix in raj_v3 (not yet tested).**
- A book order that fills partly keeps its unfilled lots reserved in `infl_up` / `infl_dn` until the next open.
  That blocks quote room on that product for the rest of the interval.
- A trades batch gets exactly one ack (`rfq/engine.py` "trades"), so the reservation could be released when the
  ack arrives.
- Small: about one partial fill per interval.

## What to test: field J (`round9/fields/bt9_j.json`)

The question is where the flow budget should sit for the c4s candidate when the rivals buy flow hard. Kalp's 15
rival seats are kept: own_base, own_sel, own_flow, deepO, deepV, gapper, crowd0/1/3/4 and impact01-05. Our seats:

| seat | bot |
| --- | --- |
| raj_v3 | the submission |
| pnl1 | raj_v3 + pnl1's settings (identical decisions to Kalp's `kalp_r9_v1` with them) |
| c4s | `raj_r9_small_c4s.py` (adaptive budget, lf 0.2-0.6) |
| c4s_fix35 | c4s, `flow_adapt` off (lf fixed at 0.35) |
| c4s_lf20 | c4s, `flow_adapt` off, lf 0.2 |
| c4s_lean | c4s + pnl1's settings (lf 0.1, adapt off, book_gamma 2.5) |
| hem_v2, fade | references |

Decide on the live-like points (`round8/harsh/live_points.py`), not on the field's own points ranking. Also split
every bot's PnL into flow and exchange (`round9/analysis/bt_decomp9.py`), to see whether own_base's exchange side
earns more than raj_v3's. If it does, its slices are the next thing to port.

## Field J, block 1 (seeds 979000-979002; `round9/results/bt9_j_report.txt`, `bt9_j_live_points.txt`, `bt9_j_decomp.md`)

Every session healthy (rc 0; no breaches, halts or stops for our bots; reaction p50 ~380-410 ms for the raj family, 94 ms
for Kalp's own_*). Paired vs raj_v3, per session:

| seat | dPnL | t | d orders | t | d notional | t | live-like grid (d vs raj_v3) | ranks at g 2 (PnL, vol, ord) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| c4s (adaptive budget) | +27.3k | +1.2 | +939 | +5.4 | +1.2M | +0.6 | 4,199 (+508) | 1, 3, 0 |
| c4s_fix35 | +49.6k | +2.2 | +402 | +0.6 | -2.7M | -1.2 | 4,182 (+491) | 1, 4, 2 |
| c4s_lf20 | +55.3k | +27.9 | -509 | -1.5 | -7.8M | -4.4 | 3,599 (-92) | 0, 10, 5 |
| c4s_lean (pnl1's settings) | +61.6k | +12.2 | -907 | -2.2 | -11.1M | -4.2 | 3,266 (-425) | 0, 13, 7 |
| pnl1 | +49.4k | +2.8 | -1,101 | -3.7 | -11.0M | -4.0 | 3,127 (-565) | 1, 13, 8 |
| own_base | +10.1k | +0.4 | +4,946 | +9.1 | +6.7M | +1.9 | 4,160 (+468) | 3, 1, 0 |
| deepV | +2.0k | +0.7 | +2,606 | +4.4 | +0.5M | +0.5 | 3,967 (+276) | 4, 3, 0 |
| hem_v2 | +15.7k | +0.5 | -52 | -0.1 | -0.3M | -0.1 | 3,954 (+262) | 1, 3, 2 |
| fade | +4.6k | +1.3 | +58 | +0.9 | +1.0M | +1.3 | 3,728 (+37) | 4, 3, 2 |

raj_v3 itself: 110.4k, 1,619 orders, 16.6M a session (14th on the field's points).

- **The flow budget of c4s should stay where it is.** Cutting it raises PnL a lot (lf 0.2: +55k, t +28) but gives up flow
  that the live-like table values more: every low-budget seat (lf 0.2, pnl1's settings, pnl1) loses 92-565 points.
  The adaptive c4s and lf fixed at 0.35 tie (+508 / +491). fix35 makes 22k more PnL with 537 fewer orders and 3.8M less
  notional than c4s, so it is the safer of the two for eligibility. Three sessions do not separate them.
- c4s leads every seat on the live-like table, own_base included (+468).

**Customer fills: what they cost (edge vs the impact-free fair, plus the 5-interval markout = the customers' horizon):**

| bot | fills | notional | edge bps | 5-int markout bps | edge + markout |
| --- | ---: | ---: | ---: | ---: | ---: |
| raj_v3 | 1,618 | 16.6M | -27.1 | -13.8 | -67.8k |
| c4s | 2,558 | 17.7M | -27.1 | -15.4 | -75.5k |
| c4s_fix35 | 2,021 | 13.9M | -24.9 | -10.2 | -48.9k |
| pnl1 | 517 | 5.6M | -22.6 | -20.2 | -23.9k |
| hem_v2 | 1,566 | 16.2M | -28.7 | -13.8 | -68.9k |
| own_base | 6,564 | 23.2M | -44.2 | +5.7 | -89.4k |
| own_flow | 7,339 | 25.6M | -49.6 | +10.4 | -100.6k |
| deepV | 4,225 | 17.0M | -50.9 | +10.8 | -68.3k |

- **The raj family's fills are adversely selected; the deep quoters' fills are not.** Quoting 25-30 bps through fair, we
  win when the rivals quote wider, and the fair then moves against us: -10 to -20 bps over the customers' horizon, for all
  three customer types. Kalp's deep quoters (own_*, deepV: 45-50 bps through fair) win most of what they quote, and their
  fills gain 6-11 bps.
- Per unit of notional the two cost about the same (raj_v3 -41 bps, c4s -43, own_base -39, deepV -40), so depth does not
  buy flow more cheaply. The deep quoters buy more of it.
- deepV (raj_v3 + Kalp's deep-quote options: grid to -400 bps, rival curves per customer class, q_alpha 1.5, flow value
  up to 60 bps) gets c4s's notional with 1.65x its orders, at a cost 7k lower. On the live-like table it is still behind
  c4s (+276 vs +508), because its PnL is not higher.
- The exchange split (`bt9_j_decomp.md`) moves hundreds of thousands between "premium" and "alpha" with the impact-free
  fair estimate, so bot-to-bot exchange comparisons from it are not reliable. Totals agree with the PnL.

Next: the solo field I_c showed `sep_all` (c4s's small fills charged wholly to their own budget) at +14.7k PnL and +2.7M
notional over c4s on the same seeds (`round9/SMALL_ORDERS.md`). So block 2 runs as field J2 (`round9/fields/bt9_j2.json`,
seeds 979003-979005): field J with c4s_lf20 and c4s_lean, both clearly behind, replaced by c4s_sa (c4s + `sep_all`,
small_frac 0.12, small_per_k 15) and c4s_fix35_sa (the same, `flow_adapt` off). The other seats are unchanged.

## Field J2, block 1 (seeds 979003-979005; `round9/results/bt9_j2_report.txt`, `bt9_j2_live_points.txt`)

Field J with c4s_lf20 / c4s_lean replaced by raj_v8 (c4s_sa) and raj_v9 (c4s_fix35_sa). Every session healthy (rc 0; no
breaches, halts or stops for our bots; reaction p50 415-440 ms for the raj family, ~100 ms for own_*). Paired vs raj_v3,
per session (seat names as run; numbered names in brackets):

| seat | dPnL | t | d orders | t | d notional | t | live-like grid (d vs raj_v3) | ranks at g 2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| c4s_sa (raj_v8) | +11.9k | +2.4 (3/3) | +3 | +0.0 | -0.0M | -0.0 | 3,859 (+167) | 3, 3, 2 |
| c4s (raj_v6) | +3.6k | +1.0 | +44 | +0.2 | -0.2M | -0.8 | 3,674 (-17) | 4, 3, 2 |
| c4s_fix35 (raj_v7) | +19.9k | +2.3 | -1,165 | -9.0 | -5.6M | -6.4 | 3,388 (-303) | 1, 6, 7 |
| c4s_fix35_sa (raj_v9) | +16.1k | +1.0 | -953 | -4.2 | -5.2M | -2.9 | 3,466 (-226) | 1, 5, 6 |
| pnl1 | +45.7k | +5.0 | -1,778 | -11.6 | -11.4M | -4.5 | 2,977 (-715) | 1, 13, 8 |
| hem_v2 | +11.7k | +8.3 (3/3) | -61 | -0.1 | +1.0M | +0.7 | 3,875 (+184) | 3, 3, 2 |
| fade (raj_v4) | -0.7k | -0.1 | -817 | -3.2 | -1.2M | -1.0 | 3,419 (-273) | 4, 4, 5 |
| own_base | -15.2k | -0.7 | +3,058 | +3.4 | +4.1M | +0.8 | 3,894 (+202) | 6, 2, 0 |
| own_sel | -10.9k | -0.4 | +3,350 | +6.2 | +7.4M | +1.6 | 3,979 (+288) | 6, 1, 0 |
| deepV | -13.2k | -3.1 | +2,517 | +5.2 | +0.0M | +0.0 | 3,779 (+88) | 6, 3, 0 |

raj_v3 itself: 107.4k, 2,348 orders, 16.8M a session. Field points (the field's own PS ranking): c4s_sa 1st (3,178), own_sel
2nd, hem_v2 3rd, c4s 4th, raj_v3 7th.

- **raj_v8 (c4s + `sep_all`) beats raj_v6 again at the same flow**: +8.2k PnL vs c4s in the same sessions (t +1.0), orders and
  notional equal; solo field I_c gave +14.7k (t +2.2). Against raj_v3: +11.9k, ahead in 3/3, flow equal.
- **A fixed 35 % budget (raj_v7, raj_v9) lost flow here** (-950 to -1,165 orders, -5M notional) and the live-like points
  with it (-226 / -303). In J block 1 it tied the adaptive budget. Pooled over J and J2 the adaptive budget is ahead; drop
  the fixed one.
- **hem_v2 leads raj_v3 on PnL in every team field** (Kalp's +7.6k, J +15.7k, J2 +11.7k with t +8.3) at the same flow. Its
  two add-ons are independent of the small-order code, so they are ported onto raj_v8 next.

## Field J3 (seeds 979006-979008; `round9/fields/bt9_j3.json`): Hem's add-ons on raj_v8

Our seats now use the numbered files (`round9/raj_bots/`). J2's code with two seats changed: raj_v7 / raj_v9 (fixed budget)
are replaced by raj_v10 = raj_v8 + Hem's group relief and mid-order tilt (`round9/strategies/make_hem.py`; its
`--check` rebuilds Hem's bot from raj_v3 with the same patches, AST-identical) and raj_v11 = raj_v8 + group relief only.
With raj_v3 / hem_v2 / raj_v8 / raj_v10 in the same sessions the field is a 2 x 2: Hem's add-ons with and without the
small-order code.

### J3 block 1 (seeds 979006-979008; `round9/results/bt9_j3_report.txt`, `bt9_j3_live_points.txt`, `bt9_j3_live_points_vs_v8.txt`, `bt9_j3_fills.txt`)

Every session healthy (rc 0; no breaches, halts or stops; reaction p50 410-435 ms for the raj family, as in J2). Paired
per session:

| seat | dPnL vs raj_v3 | t | d orders | t | d notional | t | dPnL vs raj_v8 | t | live-like grid (d vs raj_v3) | ranks at g 2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| raj_v10 | +9.9k | +1.2 | +456 | +4.9 | +1.5M | +2.0 | +5.6k | +0.4 | 4,011 (+319) | 2, 3, 2 |
| raj_v8 | +4.2k | +0.3 | +359 | +1.2 | -0.2M | -0.1 | | | 3,771 (+79) | 4, 3, 2 |
| raj_v6 | +8.5k | +0.8 | +349 | +1.2 | -0.6M | -0.7 | +4.3k | +1.1 | 3,851 (+159) | 3, 4, 2 |
| raj_v11 | +2.0k | +0.1 | +83 | +0.5 | +0.9M | +0.4 | -2.3k | -0.3 | 3,728 (+37) | 4, 3, 2 |
| hem_v2 | -9.4k | -0.8 | -144 | -0.3 | -1.9M | -3.2 | -13.6k | -1.7 | 3,383 (-309) | 6, 4, 4 |
| raj_v4 | +2.9k | +0.2 | -411 | -2.1 | -1.3M | -1.0 | -1.4k | -0.6 | 3,483 (-208) | 4, 4, 5 |
| pnl1 | +31.9k | +3.4 | -1,161 | -3.6 | -9.2M | -10.1 | +27.7k | +2.5 | 3,023 (-668) | 1, 13, 8 |
| deepV | +1.1k | +0.1 | +2,644 | +7.0 | +2.4M | +1.1 | -3.1k | -0.3 | 3,987 (+295) | 4, 2, 0 |
| own_base | -12.2k | -0.6 | +2,436 | +8.6 | +4.2M | +3.0 | -16.4k | -1.9 | 3,914 (+223) | 6, 1, 0 |
| own_sel | -14.4k | -1.5 | +3,504 | +4.9 | +9.9M | +5.3 | -18.7k | -3.5 | 3,902 (+211) | 7, 0, 0 |

raj_v3 itself: 84.4k, 1,735 orders, 13.5M a session. Field points (the field's own PS ranking): **raj_v10 1st (3,672,
P(1st) 0.48)**, deepV 2nd, own_sel 3rd, raj_v8 4th (2,958), raj_v6 5th, raj_v3 12th (2,032), hem_v2 15th.

Customer fills a session by size (notional quartile) and Q3 + Q4 fills by 100-interval block:

| seat | Q1 <=678 | Q2 <=1,682 | Q3 <=4,823 | Q4 | Q3+Q4 int 1-100 | 101-200 | 201-300 | 301-400 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| raj_v3 | 85 | 292 | 633 | 725 | 397 | 324 | 416 | 221 |
| raj_v8 | 467 | 352 | 585 | 689 | 350 | 337 | 337 | 251 |
| raj_v10 | 460 | 267 | 686 | 778 | 372 | 351 | 381 | 360 |
| hem_v2 | 68 | 223 | 642 | 658 | 230 | 478 | 420 | 171 |

- **raj_v10 led this block**: +9.9k PnL and +456 orders vs raj_v3, +5.6k vs raj_v8 at slightly more flow, 1st on the
  field's points and on the live-like grid. Hem's tilt moves fills out of the mid band (Q2 352 -> 267) into the large ones
  (Q3 + Q4 1,274 -> 1,464), and its large fills hold up in the last quarter (360 vs 251).
- **hem_v2 lost to raj_v3 here (-9.4k)**, its first negative block after +7.6k / +15.7k / +11.7k. Over the 21 team-field
  sessions so far Hem's add-ons on raj_v3 are worth about +6.9k a session; on raj_v8 they gave +5.6k in this block. The
  two estimates agree, but each block's se is 8-16k: three sessions cannot separate raj_v10 from raj_v8.
- **raj_v8 pooled over J2 + J3 (6 sessions): +8.1k vs raj_v3 (t +1.1, ahead in 5/6)**, orders +181, notional equal.
  raj_v6 +6.1k (t +1.1); raj_v8 - raj_v6 +2.0k (t +0.4).
- raj_v11 (group relief alone) is below raj_v10 on PnL and flow: the tilt is the part that adds flow.

### J3 block 2 (seeds 979009-979011) and the 6-session pool (`round9/results/bt9_j3_6s_report.txt`, `bt9_j3_6s_live_points.txt`, `bt9_j3_6s_live_points_vs_v8.txt`, `bt9_j3_6s_fills.txt`)

Every session healthy (rc 0; no breaches, halts or stops; reaction p50 385-420 ms for the raj family). Block 2 alone
reversed block 1's PnL order: vs raj_v3, raj_v10 -7.9k, raj_v8 -7.9k, raj_v6 +6.3k, hem_v2 -12.2k, raj_v4 -15.7k; the
order gains held (+700 to +1,230 for the raj_v6 family). Pooled over J3's 6 sessions, paired vs raj_v3:

| seat | dPnL | t | ahead | d orders | t | d notional | t | live-like grid (d vs raj_v3) | field points (rank) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| raj_v6 | +7.4k | +1.1 | 3/6 | +643 | +2.4 | -0.1M | -0.0 | 3,867 (+176) | 3,292 (1st) |
| raj_v10 | +1.0k | +0.1 | 4/6 | +576 | +3.2 | +0.2M | +0.2 | 3,805 (+113) | 3,190 (2nd) |
| raj_v8 | -1.8k | -0.2 | 3/6 | +714 | +2.5 | -0.2M | -0.2 | 3,831 (+139) | 2,769 (9th) |
| raj_v11 | -4.1k | -0.4 | 1/6 | +656 | +2.1 | +0.5M | +0.4 | 3,809 (+117) | 2,847 (6th) |
| hem_v2 | -10.8k | -1.5 | 1/6 | +118 | +0.4 | -1.5M | -1.6 | 3,475 (-216) | 1,749 (13th) |
| raj_v4 | -6.4k | -0.7 | 2/6 | -276 | -1.4 | -1.8M | -2.2 | 3,457 (-234) | 1,897 (12th) |
| pnl1 | +30.9k | +4.1 | 6/6 | -1,082 | -5.6 | -9.0M | -6.4 | 3,040 (-652) | 2,803 (8th) |

raj_v3 itself: 84.1k, 1,621 orders, 13.7M a session; field points 2,810 (7th). Between the candidates: raj_v10 - raj_v8
+2.8k (t +0.4), raj_v8 - raj_v6 -9.3k (t -1.9), raj_v11 - raj_v8 -2.3k (t -0.5).

**Pooled over every team-field session we ran (J, J2, J3: 12 sessions), paired vs raj_v3:**

| seat | n | dPnL | t | d orders | t | d notional | with Kalp's 12 sessions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| raj_v6 | 12 | +11.4k | +1.8 | +567 | +3.2 | +0.2M | **24 sessions: +10.9k (t +2.8)** |
| raj_v8 | 9 | +2.7k | +0.5 | +477 | +2.1 | -0.1M | |
| raj_v10 | 6 | +1.0k | +0.1 | +576 | +3.2 | +0.2M | |
| hem_v2 | 12 | +1.4k | +0.2 | +31 | +0.1 | -0.6M | 24 sessions: +6.0k (t +1.5) |
| raj_v4 | 12 | -2.2k | -0.5 | -328 | -2.3 | -0.9M | 24 sessions: +0.0k (t +0.0) |
| pnl1 | 12 | +39.2k | +6.4 | -1,261 | -8.6 | -10.1M | |

- **What is established:** the small-order code (raj_v6 and everything built on it) adds ~500-700 customer orders a session
  over raj_v3 at the same notional (t +2 to +3 in every pool), and does not cost PnL. raj_v6 is the best-supported bot:
  +10.9k (t +2.8) over 24 team-field sessions.
- **What is not:** sep_all (raj_v8) and Hem's add-ons (raj_v10, raj_v11) cannot be told apart from raj_v6 in the team
  field; each 3-session block moves their PnL differences by 8-16k. raj_v8 - raj_v6 is -3.4k over 9 sessions (t -0.7).
  sep_all's case rests on the solo field I, where raj_v6 lost -14.1k (t -2.9) to raj_v3 and raj_v8 did not (+0.5k).
- Hem's add-ons on raj_v3 (hem_v2) are +6.0k over 24 sessions (t +1.5); they did not add anything measurable on raj_v8.
- raj_v4 (fade) is flat on PnL and loses orders: dropped.

### J3 blocks 3-4: 11 sessions (seeds 979006-979016; `round9/results/bt9_j3_11s_report.txt`, `bt9_j3_11s_live_points.txt`, `bt9_j3_11s_live_points_vs_v6.txt`, `bt9_j3_11s_fills.txt`)

**Excluded: seed 979013's first run** (`out/bt9_j3_excluded/`). The machine stalled at interval 43. Eight bots were stopped
for a callback over 1 s: raj_v8, raj_v10, raj_v11, own_sel, deepV, gapper, crowd0 and crowd4. raj_v6 survived with
on_market at 1.00 s, and reaction p99 reached ~15 s. The seed was re-run clean, and seeds 979015-979016 were added. Every
counted session is healthy: rc 0, no stops, breaches or slow warnings.

Paired vs raj_v3 over the 11 sessions (raj_v3 itself: 91.6k, 1,763 orders, 14.1M a session):

| seat | dPnL | se | t | ahead | d orders | t | d notional | live-like grid (d vs raj_v3) | field points (rank) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| raj_v10 | +3.3k | 5.9k | +0.6 | 7/11 | +884 | +2.7 | +0.2M | 3,884 (+193) | 3,469 (1st, P(1st) 0.51) |
| raj_v6 | +4.9k | 5.0k | +1.0 | 6/11 | +585 | +3.3 | -0.1M | 3,771 (+79) | 3,433 (2nd) |
| raj_v8 | -2.5k | 7.7k | -0.3 | 5/11 | +534 | +2.3 | -0.8M | 3,732 (+41) | 2,710 (6th) |
| raj_v11 | -7.2k | 7.7k | -0.9 | 3/11 | +406 | +1.7 | -0.9M | 3,672 (-20) | 2,082 (12th) |
| hem_v2 | -2.9k | 7.1k | -0.4 | 4/11 | -140 | -0.6 | -1.4M | 3,533 (-158) | 2,231 (11th) |
| raj_v4 | -3.2k | 5.3k | -0.6 | 6/11 | -396 | -2.1 | -1.4M | 3,501 (-190) | 1,957 (14th) |
| pnl1 | +25.7k | 6.5k | +4.0 | 10/11 | -1,286 | -6.5 | -9.5M | 2,836 (-855) | 2,803 (5th) |

Between the candidates (11 sessions): raj_v8 - raj_v6 **-7.4k (t -1.8)**, orders equal; raj_v10 - raj_v6 -1.5k (t -0.3),
+299 orders (t +0.9), live-like +58; raj_v10 - raj_v8 +5.8k (t +1.2); raj_v11 - raj_v8 -4.7k (t -1.1).

Over every team-field session we ran (J, J2, J3: 17), paired vs raj_v3: raj_v6 +8.6k (t +1.7, ahead 10/17), +552 orders
(t +3.9); raj_v8 +0.6k (14 sessions), +420 orders; raj_v8 - raj_v6 -4.0k (t -1.0, 14). With Kalp's 12 sessions, raj_v6 is
about +9.6k (t +2.7) over 29 sessions.

- **sep_all costs PnL in the crowded team field.** raj_v8 trails raj_v6 by 4-7k at the same flow. It helped only in the
  solo field I, where raj_v6 overbought small orders. Live R6 / R7 flow was far tighter than any of our fields, so the
  team field is the closer guide. sep_all is dropped from the candidates.
- **Hem's add-ons add orders, and on raj_v8 PnL too.** raj_v10 beats raj_v8 by +5.8k and +350 orders. Mid-size and large
  fills rise (Q2 386, Q3 742 vs raj_v6's 379 / 689), and late fills hold up (Q3 + Q4, intervals 201-400: 891 vs 729).
  Group relief alone (raj_v11) does not help: the tilt is the active part.
- Next: **raj_v12 = raj_v6 + Hem's add-ons (raj_v10 without sep_all)**, `round9/raj_bots/raj_v12.py` (source
  `raj_r9_c4s_hem.py` with its own defaults; make_raj_bots `--check` OK; pre-flight passed, 226 warnings). Field J4 =
  J3 with raj_v12 in raj_v11's seat (`round9/fields/bt9_j4.json`). Block 1 is running on seeds 979017-979019.

## Field J4, block 1 (seeds 979017-979019; `round9/results/bt9_j4_report.txt`, `bt9_j4_live_points.txt`, `bt9_j4_live_points_vs_v6.txt`)

Every session healthy: rc 0, no stops, breaches or slow warnings, tick p99 133-141 ms. Paired vs raj_v3 (raj_v3 itself:
93.2k, 1,793 orders, 13.1M a session):

| seat | dPnL | t | ahead | d orders | t | d notional | dPnL vs raj_v6 | t | live-like (d vs raj_v3) | field points (rank) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| raj_v6 | +5.3k | +0.5 | 2/3 | +868 | +1.0 | +1.0M | | | 3,884 (+193) | 3,452 (2nd) |
| raj_v12 | -6.6k | -0.5 | 2/3 | +909 | +3.0 | +2.0M | -12.0k | -1.5 | 3,843 (+152) | 2,847 (4th) |
| raj_v10 | -21.1k | -1.9 | 1/3 | +266 | +0.9 | -1.1M | -26.4k | -2.2 | 3,300 (-392) | |
| raj_v8 | -22.2k | -2.5 | 0/3 | +3 | +0.0 | -1.6M | -27.5k | -2.5 | 3,258 (-433) | |
| hem_v2 | -14.1k | -1.4 | 1/3 | +24 | +0.1 | +0.4M | | | 3,558 (-134) | 2,335 (10th) |

raj_v3 was 7th on field points; deepV was 1st (P(1st) 0.94).

- **sep_all lost again, by more:** raj_v8 and raj_v10 trail raj_v6 by 26-27k in every one of the 3 sessions. Over
  J3 + J4 (14 sessions), raj_v8 - raj_v6 = **-11.7k (t -2.7)** at equal flow. raj_v12 (no sep_all) beats raj_v10 by
  +14.4k in all 3 sessions, so the loss comes from sep_all, not from Hem's add-ons.
- raj_v12 vs raj_v6: -12.0k (t -1.5) on 3 sessions, at the same orders and +1M notional. Not separable yet: in J3, Hem's
  add-ons on raj_v8 gave +5.8k.
- Pooled over our team fields (J, J2, J3, J4: 20 sessions), raj_v6 - raj_v3 = **+8.1k (t +1.8, ahead 12/20), +599
  orders (t +3.6)**, notional equal.
- Block 2 (seeds 979020-979022) is below (lost once to a container restart, re-run).

## Field J4 at 7 sessions (seeds 979017-979021, 979023-979024; same files, now 7 sessions; `bt9_j4_fills.txt`)

Seed 979022 ran twice and was excluded both times (`out/bt9_j4_excluded/`): the container restarted mid-session, then
the re-run (the first session after the restart) stalled. Its tick lateness was p99 245 ms / max 1.4 s (others 122-147),
reaction p50 was ~545 ms for every seat (others 334-385), and 13 seats had one slow warning at the same moment. It was
re-run a third time with seeds 979025-979026 (clean; results in the next section). The 7 sessions kept are clean: rc 0, no stops, no slow warnings.

Paired, 7 sessions (raj_v3 itself: 116.7k, 1,640 orders, 13.3M a session):

| seat | dPnL vs raj_v3 | t | ahead | d orders | t | dPnL vs raj_v6 | t | live-like (d vs raj_v3) | field points (rank) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| raj_v3 | | | | | | +0.1k | +0.0 | 3,691 | 3,256 (2nd) |
| raj_v6 | -0.1k | -0.0 | 4/7 | +522 | +1.4 | | | 3,732 (+41) | 3,147 (3rd) |
| raj_v12 | -11.4k | -1.9 | 2/7 | +355 | +1.4 | -11.3k | -1.7 | 3,648 (-43) | 2,370 (10th) |
| raj_v8 | -7.1k | -0.8 | 2/7 | +690 | +1.4 | -7.0k | -0.6 | 3,736 (+44) | 2,774 (7th) |
| raj_v10 | -16.2k | -2.1 | 2/7 | +283 | +1.9 | -16.1k | -2.5 | 3,532 (-159) | 1,744 (15th) |
| hem_v2 | -13.9k | -1.9 | 2/7 | -48 | -0.3 | -13.9k | -2.2 | 3,558 (-134) | 2,299 (11th) |
| pnl1 | +23.9k | +1.8 | 5/7 | -1,035 | -4.6 | +23.9k | +2.0 | 3,063 (-628) | 2,803 (6th) |
| deepV | -9.8k | -1.8 | 2/7 | +2,763 | +5.8 | | | 3,954 (+263) | 3,329 (1st) |

- **raj_v12 is dropped.** Hem's group relief + mid-order tilt on raj_v6 cost -11.3k (t -1.7, behind in 5/7) and
  gained no orders (-167). With raj_v10 (the same add-ons on raj_v8) also behind raj_v8, the add-ons do not help our
  code. Hem's own bot, hem_v2, trails raj_v3 by 13.9k here (over 24 team-field sessions: -2.0k, t -0.4).
- **raj_v6 vs raj_v3 in J4: equal PnL, +522 orders (t +1.4).** On the live-like grid that is only +41. Field points
  put raj_v3 one place higher, because raj_v6 has a wider spread (p5-p95 2,283-3,672 vs 2,639-3,289). Pooled over our
  team fields (J, J2, J3, J4; 24 sessions), raj_v6 - raj_v3 = **+6.1k (t +1.4, ahead 14/24), +543 orders (t +3.8)**,
  notional equal. Over the 20 sessions before this block it was +8.1k (t +1.8).
- **sep_all: less negative than after block 1.** raj_v8 beat raj_v6 in 2 of the 4 new sessions (s979020 +39.8k,
  s979023 +21.7k). Over J3 + J4 (18 sessions): raj_v8 - raj_v6 = -7.2k (t -1.5); raj_v10 - raj_v6 = -7.2k (t -1.8).
  The earlier -11.7k (t -2.7) on 14 sessions was partly noise, but nothing suggests sep_all helps. It stays dropped.
- Kalp's deepV led the field on points again (P(1st) 0.46), and it is the only seat ahead of raj_v3 on the live-like
  grid (+263). It gives up 9.8k of PnL for +2,763 orders and +3.0M notional a session. pnl1 makes the most PnL
  (+23.9k) but loses -628 live-like points to its thin flow.
- Small-order fills (`bt9_j4_fills.txt`, Q1 = RFQs <= 678 notional): raj_v6 503 a session vs raj_v3 38. In the larger
  quarters they are equal (Q3 + Q4: 1,300 vs 1,306).

## Field J4 at 10 sessions (seeds 979017-979026; `bt9_j4_report.txt`, `bt9_j4_live_points.txt`, `bt9_j4_live_points_vs_v6.txt`, `bt9_j4_fills.txt`)

The third run of 979022 and the new seeds 979025-979026 are clean: tick p99 138-150 ms, max <= 230 ms, raj_v3 reaction
p50 359-388 ms, no stops or slow warnings. The files above now cover all 10 sessions.

Paired, 10 sessions (raj_v3 itself: 114.0k, 1,572 orders, 14.2M a session):

| seat | dPnL vs raj_v3 | t | ahead | d orders | t | dPnL vs raj_v6 | t | live-like (d vs raj_v3) | field points (rank) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| raj_v3 | | | | | | -7.8k | -1.0 | 3,691 | 3,136 (2nd) |
| **raj_v6** | **+7.8k** | +1.0 | 7/10 | **+718** | +2.5 | | | **3,881 (+190)** | **3,497 (1st, P(1st) 0.61)** |
| raj_v12 | -4.0k | -0.6 | 4/10 | +514 | +2.6 | -11.8k | -1.6 | 3,788 (+97) | 2,613 (9th) |
| raj_v8 | -0.9k | -0.1 | 5/10 | +711 | +2.1 | -8.7k | -1.1 | 3,830 (+138) | 2,769 (7th) |
| raj_v10 | -9.6k | -1.3 | 4/10 | +433 | +2.7 | -17.3k | -2.1 | 3,642 (-49) | 2,105 (13th) |
| raj_v4 | -0.4k | -0.1 | 4/10 | -159 | -0.8 | | | 3,563 (-128) | 2,545 (10th) |
| hem_v2 | -11.1k | -2.0 | 3/10 | -18 | -0.1 | | | 3,585 (-106) | 2,153 (12th) |
| pnl1 | +28.6k | +2.9 | 8/10 | -985 | -6.0 | | | 3,021 (-670) | 2,803 (6th) |
| deepV | -10.2k | -2.6 | 2/10 | +2,956 | +8.3 | | | 3,897 (+206) | 3,008 (3rd) |

Pooled, paired:

| comparison | J3 + J4 (21 sessions) | every team-field session (J, J2, J3, J4) |
| --- | --- | --- |
| raj_v6 - raj_v3 | +6.3k (t +1.4, 13/21), +648 orders (t +4.0) | **27: +8.3k (t +2.0, 17/27), +614 orders (t +4.5)** |
| raj_v8 - raj_v6 | -8.0k (t -1.9, 7/21), -30 orders | 24: -6.0k (t -1.5, 9/24), -32 orders |
| raj_v10 - raj_v6 | -9.1k (t -1.9, 8/21), +21 orders | 21: same |
| raj_v4 - raj_v3 | -1.9k, -283 orders (t -2.1) | 27: -1.0k, -305 orders (t -2.6) |
| hem_v2 - raj_v3 | -6.8k (t -1.5) | 27: -2.3k (t -0.5), -77 orders |
| pnl1 - raj_v3 | +27.1k (t +4.8), -1,143 orders | 27: +31.7k (t +6.3), -1,209 orders (t -10.7) |
| deepV - raj_v3 | -14.7k (t -3.3), +2,615 orders | 27: -12.7k (t -3.5), +2,603 orders (t +12.4) |

- **raj_v6 is the best of our seats in the crowded team fields:** +8.3k PnL (t +2.0) and +614 orders (t +4.5) over
  raj_v3 in 27 sessions, notional equal. In J4 it is 1st on field points and +190 on the live-like grid. Its small-order
  fills (Q1 <= 678) are 533 a session against raj_v3's 30, and it also fills more mid and large orders (Q3 + Q4 1,384 vs
  1,287).
- raj_v12 (Hem's add-ons on raj_v6) stays dropped: -11.8k vs raj_v6 (t -1.6) and -204 orders.
- **sep_all (raj_v8) loses to raj_v6 here (-6.0k, t -1.5, 24 sessions) but won in the solo field I** (+14.7k, t +2.2,
  3 seeds; `round9/SMALL_ORDERS.md`). In the team fields five of our variants share the small orders; live there is
  one bot of ours. The next test removes that difference (field K below).

## Field K: one seat of ours against J4's rivals (fresh seeds 980000..; `round9/fields/bt9_ka.json`, `bt9_kb.json`, `bt9_kc.json`)

Field I had one seat of ours but older rivals (no deep quoters); fields J-J4 had the strong rivals but five or six seats
of ours sharing the small orders. Field K has both: J4's rivals (pnl1, hem_v2, own_base / own_sel / own_flow, deepO,
deepV, gapper, crowd0/1/3/4, impact01-05), the five non-raj rivals of field I (harsh_v2, v2_qpos, qpos, harsh_v1,
best_r9), and one seat of ours: raj_v3 (K_a), raj_v6 (K_b) or raj_v8 (K_c). The three fields run on the same seeds
and are paired by seed.

**Seeds 980000-980001 (`round9/results/bt9_k_pair_v6.txt`, `bt9_k_pair_v8.txt`, `bt9_k_pair_v8_vs_v6.txt`).** All six
runs rc 0, no stops, slow warnings or breaches; our seat's reaction p50 354-425 ms. Field K is heavier than J4 (rivals
trade inside the interval; load ~10-12 on 4 CPUs) and every run has one or two short pauses (the longest gap between
trades inside an interval: 1.6-2.2 s, once per session, mid- or late-session, in all three seats' runs, not at our own
activity). In K_a's two runs 15-16 seats saw one reaction above 2 s from it. Kept: about half an interval in 400.

| per session, paired by seed | raj_v3 (K_a) | raj_v6 (K_b) | raj_v8 (K_c) |
| --- | ---: | ---: | ---: |
| s980000 PnL / orders / notional | 95.2k / 1,509 / 15.7M | 91.4k / 3,499 / 15.2M | 72.1k / 2,320 / 13.7M |
| s980001 | 110.0k / 1,987 / 14.7M | 104.6k / 2,188 / 12.8M | 112.7k / 2,537 / 14.5M |
| d PnL vs raj_v3 (t) | | -4.6k (-5.7, 0/2) | -10.2k (-0.8, 1/2) |
| d orders vs raj_v3 | | +1,096 | +680 |
| live-like vs raj_v3 | | +69 | -62 |

- Against the deep quoters, the small-order code adds far fewer orders than in field I (+700 to +1,100 a session, not
  +5,400 to +5,600): own_* and deep* already take most small orders. The PnL cost is small for raj_v6.
- The rivals' PnL moves by 2-48k between runs on the same seed. Two seeds are a direction only.

**Seed 980002 (3 seeds now; same files, overwritten).** All three runs rc 0, no stops, slow warnings or breaches in
our seats (impact01-05 breach 11-16 times in every K run, as designed). Pauses: K_a one 1.7 s gap, K_c none, K_b one
2.8 s gap at about 1,981 s (interval ~396), when harsh_v1, best_r9 and gapper had their one reaction near 3 s and the
tick was 2.5 s late. Kept, like the earlier ones (the field's own load: nothing else ran). The 4.2-4.6 s gap at about
2,003 s in every run is the session end, not a pause.

| per session, paired by seed | raj_v3 (K_a) | raj_v6 (K_b) | raj_v8 (K_c) |
| --- | ---: | ---: | ---: |
| s980000 PnL / orders / notional | 95.2k / 1,509 / 15.7M | 91.4k / 3,499 / 15.2M | 72.1k / 2,320 / 13.7M |
| s980001 | 110.0k / 1,987 / 14.7M | 104.6k / 2,188 / 12.8M | 112.7k / 2,537 / 14.5M |
| s980002 | 176.4k / 2,091 / 17.4M | 178.9k / 3,368 / 15.7M | 123.7k / 2,766 / 16.1M |
| d PnL vs raj_v3 (t, ahead) | | -2.2k (-0.9, 1/3) | -24.4k (-1.5, 1/3) |
| d orders vs raj_v3 (t) | | +1,156 (+2.2) | +679 (+9.0) |
| d notional vs raj_v3 (t) | | -1.37M (-3.4) | -1.16M (-2.1) |
| live-like vs raj_v3 | | **+90** | -257 |

raj_v8 - raj_v6: -22.1k (t -1.2, 1/3), -477 orders, live-like -316. **raj_v8 is dropped**: it trails raj_v6 here and
over 27 team-field sessions (-6.0k, t -1.5). Field K continues with K_a and K_b only.

Where raj_v6's notional goes (customer fills per session by order notional; edge = what we paid against the reference
price at the fill; `python3` snippet over `trades.csv`, same split in J4's 10 sessions):

| order notional | K: raj_v3 fills / notional / edge | K: raj_v6 | J4: raj_v3 | J4: raj_v6 |
| --- | ---: | ---: | ---: | ---: |
| < 700 | 106 / 0.05M / -0.3k | 1,170 / 0.42M / -4.3k | 33 / 0.02M / -0.1k | 551 / 0.20M / -2.0k |
| 700-1.7k | 258 / 0.32M / -1.6k | 439 / 0.49M / -2.5k | 257 / 0.32M / -1.5k | 360 / 0.41M / -2.0k |
| 1.7k-4.8k | 633 / 1.95M / -8.9k | 665 / 2.00M / -8.5k | 548 / 1.67M / -7.1k | 636 / 1.96M / -8.4k |
| 4.8k-12k | 517 / 3.78M / -16.1k | 442 / 3.27M / -13.5k | 419 / 3.08M / -12.1k | 448 / 3.32M / -13.6k |
| > 12k | 349 / 9.85M / -35.0k | 302 / 8.40M / -28.9k | 314 / 9.07M / -33.0k | 295 / 7.97M / -25.9k |
| total edge | -61.8k | -57.7k | -53.8k | -51.9k |

- The total spent on flow is about the same: the budget binds. raj_v6 moves 6-7k a session from orders above 12k
  notional into small and middle orders. That is +600 to +1,200 orders for -1.1 to -1.5M notional, and live-like
  points count it as a gain (+90 in K, +190 in J4).
- A small fill is charged to the main flow budget up to the 40 bps floor and only the rest goes to the small budget
  (cap_sep), so small orders still take from the large ones. raj_v8 (`sep_all`) charges all of it to the small budget,
  but it gets fewer small fills, about the same large-order notional and a worse PnL.

**Seeds 980003-980004 (K_a and K_b only from here; `bt9_k_pair_v6.txt` overwritten, 4 paired seeds; K_a 980004 waits
for its K_b run).** All rc 0; no stops, slow warnings or breaches. K_b 980003 and K_a 980004 clean (no gap above 1.5 s
except the session end). K_a 980003 had three short pauses (1.5-1.8 s) between about 1,477 and 1,531 s, with one
reaction of 2.1-2.5 s for 11 rival seats; raj_v3's own reaction max was 976 ms. Kept, as before.

| per session | raj_v3 (K_a) | raj_v6 (K_b) | d |
| --- | ---: | ---: | ---: |
| s980003 PnL / orders / notional | 84.8k / 1,413 / 17.2M | 84.7k / 2,646 / 16.4M | -0.1k / +1,233 / -0.84M |
| 4 seeds: d PnL (t, ahead) | | | -1.7k (-1.0, 1/4) |
| 4 seeds: d orders (t) | | | +1,175 (+3.2, 4/4) |
| 4 seeds: d notional (t) | | | -1.24M (-3.9, 0/4) |
| live-like vs raj_v3 | | | **+104** |

**Seeds 980004-980005: 6 paired seeds (`bt9_k_pair_v6.txt`, `bt9_ka_report.txt`, `bt9_kb_report.txt`,
`bt9_ka_decomp.md`, `bt9_kb_decomp.md`).** All rc 0; no stops, slow warnings or breaches of ours. K_b 980004 had one
1.9 s pause at about 1,255 s (12 rival seats had one reaction of 2.3-2.6 s; raj_v6's max was 916 ms), K_b 980005 two
of 1.6 s, K_a 980005 none. Kept, as before.

| per session | raj_v3 (K_a) | raj_v6 (K_b) | d |
| --- | ---: | ---: | ---: |
| s980004 PnL / orders / notional | 101.0k / 2,764 / 17.1M | 87.7k / 2,954 / 13.3M | -13.3k / +190 / -3.79M |
| s980005 | 111.0k / 1,253 / 13.9M | 92.1k / 2,478 / 14.0M | -19.0k / +1,225 / +0.09M |
| 6 seeds: d PnL (t, ahead) | | | -6.5k (-2.0, 1/6) |
| 6 seeds: d orders (t) | | | +1,019 (+3.6, 6/6) |
| 6 seeds: d notional (t) | | | -1.44M (-2.6, 1/6) |
| live-like vs raj_v3 | | | +55 |
| field points (own field, 6 sessions) | 3,369.6, 1st | 3,298.7, 2nd (qpos 1st) | -71 |

Where the PnL goes (`round9/analysis/bt_decomp9.py`, per session):

| | K: raj_v3 | K: raj_v6 | J4 (same sessions): raj_v3 | J4: raj_v6 |
| --- | ---: | ---: | ---: | ---: |
| customer flow, net (edge + alpha to settlement) | -76.0k | -63.3k | -38.8k | -48.9k |
| exchange, net | 221.3k | 204.1k | 153.9k | 169.8k |

- In K, raj_v6 does better on customers (+12.7k) and worse on the exchange (-17.2k). In J4 it is the other way round
  (-10.1k customers, +15.9k exchange). The book is the same code in both bots, and the exchange result by time
  bucket swings by tens of k between runs. **The PnL difference between raj_v6 and raj_v3 is noise of this size**:
  -6.5k (t -2.0) in K, +8.3k (t +2.0) in the team fields.
- What is stable: raj_v6 adds +600 to +1,200 orders a session; in a field with one seat of ours it loses 1.2-1.4M
  notional (8-9 %).

Live-like surface (`live_points(r_pnl, r_not, r_ord)` vs raj_v3): raj_v6's ratios (0.942, 0.910, 1.555) give +55; the
same with notional back to 1.0 gives +141; (0.92, 1.0, 1.5) gives +116; (0.942, 1.0, 1.3) gives +62. Getting the
notional back while keeping the orders is worth about +60 to +90; trading orders for notional at the same cost is not.

Why the notional falls: raj_v8 (sep_all, the small fills off the main budget) loses as much large-order notional as
raj_v6, so it is not only the shared budget. The per-size learner sees that rivals quote less deep on large orders and
quotes shallower there; with the tilt at its orders end (we trail the deep quoters more in fills than in notional), a
unit of notional is worth only flow_bonus_bps / 2 = 3 bps. **Next: raj_v13 = raj_v6 with flow_bonus_bps 12** (the
notional bonus doubled; orders bonus unchanged), field K_d (`round9/fields/bt9_kd.json`), seeds 980000-980005, paired
with K_a and K_b.

**Field K_d, seeds 980000-980002 (`bt9_k_pair_v13.txt`, `bt9_k_pair_v13_vs_v6.txt`).** All rc 0; no stops, slow
warnings or breaches; raj_v13's reaction max 924-1,038 ms; one 1.5 s pause (980001). Clean.

| per session, 3 seeds | raj_v3 | raj_v6 | raj_v13 |
| --- | ---: | ---: | ---: |
| PnL | 127.2k | 124.9k | 116.2k |
| orders | 1,862 | 3,018 | 2,814 |
| notional | 15.95M | 14.58M | 16.90M |
| d PnL vs raj_v3 (t, ahead) | | -2.2k (-0.9, 1/3) | **-11.0k (-11.1, 0/3)** |
| d notional vs raj_v3 (t) | | -1.37M (-3.4) | +0.95M (+0.4; +2.3M, -4.1M, +4.7M) |
| live-like vs raj_v3 | | +90 | +103 |
| fills / notional / edge, orders > 12k | 349 / 9.85M / -35.0k | 302 / 8.40M / -28.9k | 360 / 10.86M / -38.4k |
| fills / notional, orders 4.8-12k | 517 / 3.78M | 442 / 3.27M | 442 / 3.25M |
| fills, orders < 700 | 106 | 1,170 | 988 |
| total customer edge | -61.8k | -57.7k | -64.5k |

- The doubled notional bonus wins the largest orders back (above raj_v3's), but not the 4.8-12k ones, and costs
  about 9k a session against raj_v6 (t -3.0) and 11k against raj_v3 at the same seeds, steadily (0/3).
- Notional per session swings by 4M either way: a few orders above 12k notional make the difference.
- Live-like +103 vs raj_v6's +90 on the same three seeds: no better yet. Seeds 980003-980005 running.

**Field K_d at 6 seeds (`bt9_k_pair_v13.txt`, `bt9_k_pair_v13_vs_v6.txt`, `bt9_kd_report.txt`).** Seeds 980003-980005
rc 0; no stops, slow warnings or breaches; one 1.7 s pause (980003). Clean.

| per session, 6 seeds | raj_v3 (K_a) | raj_v6 (K_b) | raj_v13 (K_d) |
| --- | ---: | ---: | ---: |
| d PnL vs raj_v3 (t, ahead) | | -6.5k (-2.0, 1/6) | -5.0k (-1.4, 2/6) |
| d orders vs raj_v3 (t) | | +1,019 (+3.6) | +1,020 (+3.2, 6/6) |
| d notional vs raj_v3 (t) | | -1.44M (-2.6) | **+0.87M (+0.7, 4/6)** |
| live-like vs raj_v3 | | +55 | **+158** |
| field points (own field) | 3,369.6, 1st | 3,298.7, 2nd | 3,449.9, 2nd (qpos 1st; P(1st) 0.28) |
| fills / notional / edge, orders > 12k | 347 / 10.01M / -36.3k | 318 / 8.56M / -30.8k | 353 / 11.12M / -42.1k |
| fills / notional, 4.8-12k | 509 / 3.72M | 445 / 3.32M | 414 / 3.07M |
| fills, < 700 | 98 | 1,116 | 1,087 |
| total customer edge | -62.7k | -59.7k | -67.9k |

raj_v13 - raj_v6: +1.6k (t +0.2, 2/6), orders equal, **+2.32M notional (t +2.1, 5/6)**. raj_v13 keeps all of
raj_v6's orders gain and wins the notional back (now above raj_v3), paying about 8k a session more customer edge; the
PnL difference is again inside the noise. **raj_v13 is the best of the three in the one-seat field.** Next: team field
J5 (`round9/fields/bt9_j5.json` = J4 with raj_v13 in raj_v12's seat; seeds 979027..) to set it beside raj_v6 and
raj_v3 in the same sessions.

## Field J5, block 1 (seeds 979027-979029; `bt9_j5_report.txt`, `bt9_j5_live_points.txt`, `bt9_j5_live_points_vs_v6.txt`, `bt9_j5_fills.txt`, `bt9_j5_decomp.md`)

J5 = J4 with raj_v13 in raj_v12's seat. Three sessions, rc 0, no stops or slow warnings; tick lateness max 216-414 ms;
the only trade gaps are the session end; own_sel / own_flow breach once each (rivals). Clean, all kept.

| per session, 3 seeds | raj_v3 | raj_v6 | raj_v13 | raj_v8 |
| --- | ---: | ---: | ---: | ---: |
| PnL | 146.7k | 120.7k | 118.4k | 146.8k |
| d PnL vs raj_v3 (t) | | -26.0k (-2.3) | -28.3k (-4.1) | +0.1k (+0.0) |
| orders (d vs raj_v3, t) | 1,836 | 1,908 (+72, +0.4) | **1,177 (-659, -1.8)** | 2,326 (+490, +3.3) |
| notional | 16.06M | 12.42M | 14.84M | 15.84M |
| fills Q1 <= 678 / Q2 / Q3 / Q4 | 27 / 194 / 730 / 885 | 443 / 290 / 507 / 667 | **87** / 113 / 335 / 642 | 473 / 299 / 692 / 861 |
| live-like vs raj_v3 | | -428 | -603 | +79 |
| field points (rank) | 3,249.1 (2nd) | 2,169.2 (11th) | 2,006.1 (13th) | 3,501.9 (1st) |

- **raj_v13 loses the small orders to its own siblings here.** Alone in field K it fills 1,065 orders below 700
  notional a session (raj_v6 alone: 1,090); in J5, next to raj_v6 and raj_v8, only 87 (raj_v6 443, raj_v8 473), and
  fewer mid orders too. Probable cause: the doubled notional bonus spends the same flow budget faster, so the budget
  multiplier `lam` settles lower and raj_v13 bids less on small orders than raj_v6, which then takes them at the
  same learned prices. Live there is one bot of ours, so J5 understates raj_v13; but it also shows raj_v13 is weaker
  than raj_v6 against a rival that bids for small orders the way raj_v6 does.
- The PnL gaps flip between sides again (`bt9_j5_decomp.md`): raj_v13 is +28k better than raj_v3 on customers and
  55k worse on the exchange (alpha 35.6 vs 39.0 bps on ~144M); raj_v6 the other way round. Three seeds, noise-sized.
- These three seeds are bad for the raj_v6 family. Pooled over every team-field session (J, J2, J3, J4, J5; c4s =
  raj_v6, c4s_sa = raj_v8): **raj_v6 - raj_v3 = +4.9k (t +1.1, ahead 17/30), +559 orders (t +4.4)**; raj_v8 - raj_v6
  -2.4k (t -0.6, 27), raj_v8 - raj_v3 -0.0k, +536 orders (t +3.3).
- Next: the decision is between raj_v3, raj_v6 and raj_v13 as the single seat we will have live, so the next blocks
  extend the one-seat field K (K_d raj_v13 and K_a raj_v3, seeds 980006-980008) instead of J5.

**Field K at 9 seeds (K_a raj_v3 and K_d raj_v13, seeds 980000-980008; `bt9_k_pair_v13.txt`, `bt9_ka_report.txt`,
`bt9_kd_report.txt`).** Seeds 980006-980008 rc 0 in both runs; no stops, slow warnings or breaches of ours (crowd4
breached once); our seats' reaction max 0.82-1.12 s; tick lateness max 0.22-1.53 s and one or two 1.6-1.8 s pauses
(K_a 980006: two, with ten rivals' worst reaction 2.1-2.4 s; K_d 980007: one), the same as K's first six seeds
(0.21-2.50 s). Kept. Every seat on the subprocess runner (ours, pnl1, harsh_v2, qpos, hem_v2) has ~240 late = rejected
messages a session in K, as at 6 seeds: a property of the heavier field, not of our bot.

| per session | raj_v13 - raj_v3, 6 seeds | 980006-980008 | **9 seeds** |
| --- | ---: | ---: | ---: |
| d PnL (t, ahead) | -5.0k (-1.4, 2/6) | +5.3k, -23.1k, -6.7k | **-6.0k (-1.8, 3/9)** |
| d orders (t) | +1,020 (+3.2) | +344, -206, -453 | **+645 (+2.3, 7/9)** |
| d notional (t) | +0.87M (+0.7) | -0.60M, +0.16M, -3.64M | **+0.13M (+0.1, 5/9)** |
| live-like vs raj_v3 | +158 | | **+62** |
| field points (own field) | 3,449.9 vs 3,369.6 | | **3,294.0 (2nd) vs 3,355.4 (2nd)** |

| orders by notional, 9 seeds, a session | raj_v3 fills / notional / edge | raj_v13 |
| --- | --- | --- |
| < 700 | 104 / 0.05M / -0.2k | 930 / 0.33M / -3.3k |
| 700-1,700 | 287 / 0.35M / -1.6k | 318 / 0.35M / -1.7k |
| 1,700-4,800 | 638 / 1.95M / -8.8k | 554 / 1.69M / -7.2k |
| 4,800-12k | 497 / 3.62M / -15.5k | 376 / 2.78M / -11.5k |
| > 12k | 331 / 9.58M / -35.4k | 325 / 10.53M / -41.1k |
| total customer edge | -61.4k | -64.8k |

- On the new seeds raj_v13 still takes 520-711 small orders a session (raj_v3 25-227), but raj_v3 takes more of the
  mid orders (1.7-12k), so the orders gain fell (two of three seeds below raj_v3). Fill counts are bursty: one
  100-interval block can hold 2,500 of a session's fills, so a seed's order count swings by +-1,000.
- **raj_v13 vs raj_v3 in the one-seat field: +645 orders (t +2.3), notional equal, -6.0k PnL (t -1.8): +62 on the
  live-like grid, and 61 points behind raj_v3 on the field's own points.** The gain is small and not clearly
  positive. Next: K_b (raj_v6) on 980006-980008, so all three have the same 9 seeds.

**Field K, all three at 9 seeds (980000-980008; `bt9_k_pair_v6.txt`, `bt9_k_pair_v13.txt`, `bt9_k_pair_v13_vs_v6.txt`,
`bt9_ka/kb/kd_report.txt`).** K_b 980006-980008 rc 0; no stops or slow warnings of ours (reaction max 0.79-1.43 s);
980008 had one 2.3 s pause (tick lateness 2.1 s, four rivals' worst reaction 2.4-2.8 s), inside K's earlier range
(kb 980002: 2.8 s, kept). Kept.

| per session, 9 seeds, one seat of ours | raj_v3 | raj_v6 | raj_v13 |
| --- | ---: | ---: | ---: |
| PnL | 110.8k | 106.3k | 104.7k |
| d PnL vs raj_v3 (t, ahead) | | -4.5k (-1.1, 2/9) | -6.0k (-1.8, 3/9) |
| d orders vs raj_v3 (t, ahead) | | +816 (+2.9, 8/9) | +645 (+2.3, 7/9) |
| d notional vs raj_v3 (t) | | -1.60M (-2.0) | +0.13M (+0.1) |
| live-like vs raj_v3 | | +35 | +62 |
| field points in its own field (rank) | **3,355.4 (2nd)** | 3,026.9 (5th) | 3,294.0 (2nd) |

raj_v13 - raj_v6: -1.6k (t -0.3), -171 orders (t -0.7), +1.73M notional (t +1.8, 7/9); live-like -37 vs raj_v6.

- **In the one-seat field (the live set-up) neither raj_v6 nor raj_v13 beats raj_v3.** Both buy 650-800 orders a
  session (t +2.3 to +2.9) for 4.5-6k PnL (t -1.1 to -1.8); on the live-like grid that is worth +35 / +62 (about 1-2 %),
  and on the field's own PS points raj_v3 is ahead of both.
- The team fields (30 sessions, five of our seats sharing the small orders) favoured raj_v6 more (+4.9k, t +1.1,
  +559 orders; J4 live-like +190), but J5 showed how much those fields depend on our own seats competing.
- **Conclusion: keep raj_v3 as the submission.** raj_v6 / raj_v13 are an orders-for-PnL trade whose points value is
  inside the noise in every field we ran.
