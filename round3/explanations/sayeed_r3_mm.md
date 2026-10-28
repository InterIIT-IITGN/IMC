# `round3/strategies/sayeed_r3_mm.py`: Round 3 market maker

Same trend book and hedging as `final_submission/3089_round3.py` (EWMA momentum on the factors A + C and B + C, informed-flow
tilt from FK5S / H3VN / MR8Y, every fill hedged to the book, C quoted off A + B, gap arb at ±0.12). With
`guard_full=0, edge_small=-0.05, edge_big=-0.05` it reproduces 3089 exactly. Two changes to quoting:

1. **Edge by RFQ size.** The orders ranking counts RFQs; a size-2 RFQ buys an order for a fifth of the edge a size-10 one costs.
   Sizes <= 4 get `edge_small` (-0.08), size 10 gets `edge_big` (-0.03), both times the product's vol scale.
2. **Eligibility guard.** Edge = `edge_safe` (+0.02) + g × (size edge − `edge_safe`), with g = 0.7 at session start, rising
   linearly to 1 when the session PnL reaches `guard_full` (60) and falling to 0 as it goes to about −140. Through-fair quotes
   are paid for out of the book's earnings; if prices don't trend, the bot falls back to positive edge.

## Results (synth, customers fit unless stated)

| test | 3089_round3 | sayeed_r3_mm |
| --- | ---: | ---: |
| points, 6 populations (seeds 9000+, 3 × 50) | 1901 ×5, trend 1893 | 1901 ×5, trend 1893 |
| points, wrong informed ids, trend pop | 1885 (min 1853) | 1893 (min 1877) |
| avg PnL in points runs (naive … sleepy) | 300 – 435 | 342 – 437 |
| **PnL, no drift (`--drift-mult 0`), fit / impact** | **−62 / +7** | **−11 / +56** |
| replay of real history, field mixed / tight | 386 / 380 | 403 / 396 |

It scores the same or better on points everywhere tested, earns more PnL, and roughly halves the loss in a market with no drift.
In the no-drift + look-ahead-informed world it is still slightly negative (−11 ± 22): `edge_big=-0.02, g0=0.6` or a higher
`edge_safe` would push that positive at the cost of a rank against the `trend` population.

Pre-flight: `python r3/r3_demo.py --bot round3/strategies/sayeed_r3_mm.py --check-only` passes (6 warnings about quoting
through the market, intended).
