# R9: what the teammates' bots do differently, and what to take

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
