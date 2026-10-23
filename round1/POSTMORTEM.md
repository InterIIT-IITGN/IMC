# Round 1 post-mortem (team 3089)

Source: the organisers' results in [`results/`](results/) (100 sessions, 23 teams). Every number below comes
from the scripts in [`analysis/`](analysis/); run them from the repo root, e.g. `python round1/analysis/r1_analyze.py`.

## Result in points (the real standings)

The PnL view below understates how the field beat us. Competition points come from three rankings (net PnL,
customer volume, customer orders filled; see CLAUDE.md). `python round1/analysis/r1_points.py`:
**we were 14th of 23 with 44.8 points; the leader had 141.5.** Team 5624, 16th on PnL, scored 99.5 (1st in volume and orders);
the five loss-leaders scored 75-100 each. Arb only would have scored 83; arb plus a few hundred positive-edge fills about 146.
So the loss-leaders were not simply losing: their customer volume bought points that PnL does not show.

## Result (PnL only)

12th of 23. Mean 8.31 per session (sd 4.31, 97 of 100 sessions positive). First place, team 4389, averaged 10.02.

| Team | Mean / session | Customer PnL / s | Exchange PnL / s | Fees / s | Customer trades (100 s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4389 (1st) | 10.02 | -1.27 | 11.29 | 5.57 | 64 |
| 4860 (2nd) | 9.16 | 0.00 | 9.16 | 5.54 | **0** |
| 8914 (3rd) | 9.13 | 0.04 | 9.09 | 4.70 | 3 |
| **3089 (us, 12th)** | **8.31** | **-1.31** | **9.62** | 4.91 | 12 |
| 5624 (17th) | 6.06 | -7.76 | 13.82 | 5.69 | 840 |
| 8511 (19th) | 5.54 | -4.80 | 10.33 | 6.17 | 814 |

Customer and exchange PnL mark each trade to its settlement price; fees are shown separately and already included.

## What actually happened

**1. Round 1 was an exchange-arbitrage round, not a market-making round.** There were 3 RFQs per interval and
12 intervals: 36 RFQs per session. Almost every team ran the same trade: short 50 A / long 25 B (or the
reverse) whenever B was cheap (rich) against 2A, held to settlement where B = 2A exactly, and flipped when the
gap changed sign. That trade made 12-15 per session gross for 19 of the 23 teams. Team 4860 came 2nd with no
customer trades at all.

**2. Every RFQ cleared through the exchange price, so the flow was a loss.** All 3,600 RFQs were filled, and
the winning price was on the customer's side of the exchange mid every time:

| Size | A: winning edge per unit (mean, p10..p90) | B: winning edge per unit |
| --- | --- | --- |
| 2 | -0.136 (-0.215..-0.059) | -0.156 (-0.230..-0.071) |
| 4 | -0.096 (-0.137..-0.039) | -0.114 (-0.172..-0.050) |
| 10 | -0.055 (-0.079..-0.031) | -0.076 (-0.132..-0.034) |

(edge = dealer's price advantage over the exchange mid at matching; negative = the dealer paid the customer.)
The shrinking-with-size pattern fits rivals paying a roughly fixed "win bonus" per order. Five teams (5624,
8511, 9786, 5709, 7669) took about 90% of the flow and each lost 5-9 per session on it. They finished 15th-19th.

**3. Our undercutting did not "fail"; it correctly declined losing trades.** Our learned-markup quoter priced
B off 2A and only won when that left positive edge: 12 wins, all B, at +0.081 per unit against fair. To win
more we would have had to match prices worth -0.10 per unit. Our customer PnL of -1.31 per session is 12
trades held through large moves: noise at that sample size, not a pricing error.

**4. The gap to 1st place was arbitrage execution.** Per session, against us:
4389 +1.70 (se 0.59), 4860 +0.85 (se 0.35). The arb table (`r1_arb.py`):

| Team | Gap captured / s | B units traded / s | Flips / s | Avg entry gap |
| --- | ---: | ---: | ---: | ---: |
| 4389 | 14.80 | 140 | 2.24 | 0.106 |
| 4860 | 14.70 | 139 | 2.27 | 0.112 |
| 3089 | 13.34 | 123 | 2.95 | 0.124 |

We entered at good gaps but flipped most often (2.95 per session) through flat, often at less than full size
(trim and cap rules ended 3+ sessions at 44/22 instead of 50/25). The best teams sat at the full 50/25 and
flipped only on a sign change.

**5. Customers were uninformed.** The customer's side predicts nothing about later prices (signed move per
unit after 1, 3, 10, 30 updates: +0.000, -0.007, +0.008, -0.007, all within one standard error). Scoring is
total PnL over 100 sessions, which is close to risk-neutral. So inventory from random customer flow has no
expected cost, and hedging it only buys variance reduction at a fee. Everyone paid about 5 per session
in fees, half of a typical session's PnL.

## What this means for Round 2

- Round 2 has 50 RFQs per interval and 20 intervals: 1,000 RFQs (about 5,300 units) per session, 28 times
  Round 1. The customer flow is now the main prize. The exchange arb is capped by position limits and
  stays about the same size.
- Rivals who paid -0.10 per unit for flow in R1 would lose about 500 per session doing the same in R2. Expect
  most of them to widen; some will not. Our quoter must learn the live clearing price and undercut only
  while that is still profitable against **fair value** (the settlement formula), not the exchange price.
- With uninformed flow and risk-neutral scoring, drop hedging. Use inventory skew to stay inside the limits
  and to keep capacity on both sides.
- Fees matter: at R1 rates, the round trip we would have paid to hedge 5,300 units is more than any plausible edge.
