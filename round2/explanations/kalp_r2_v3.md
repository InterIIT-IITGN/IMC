# kalp_r2_v3

| | |
| --- | --- |
| File | `round2/strategies/kalp_r2_v3.py` |
| Based on | `kalp_r2_v2.py` (itself `kalp_r2_v1.py` + Kaplan-Meier win model) |
| Status | current Round 2 main line; not final |
| Exchange trading | none, except the penalty guard (`penalty_guard=True`) |

## How it quotes one RFQ

1. **Fair value** from the settlement formula on the exchange prices of A and B: C = 2A, D = 2B, E = 2A + 2B.
   The C/D/E exchange gaps are edge we capture and exchange-priced rivals give away.
2. **Toxicity adjustment** (expected markout of this RFQ, added to fair):
   - *Flow alpha / VPIN.* For each interval, the normalised customer imbalance per factor:
     x = sum(side x qty x factor weight) / sqrt(sum((qty x weight)^2)). Under random flow it is N(0,1), so
     E|x| = 0.80. An online regression of the following factor move on x gives beta. The shift
     beta x x x sigma is applied only when the regression's t-stat exceeds `gate_t` (1.0), or VPIN (EWMA of |x|)
     exceeds `vpin_gate` (1.15) times its random-flow level. Both gates ramp from 0 to 1.
   - *Per-customer markout.* Each RFQ (won or not) is scored at `horizon` updates: side x fair move /
     expected move size. A customer's shrunk mean score raises our price for that customer, gated on its t-stat.
   - *VPIN widening.* `min_edge` is multiplied by 1 + 0.5 x (VPIN ratio - 1)+.
3. **Inventory skew**: kappa (0.4) x product vol x position / effective limit. The effective limit is the
   interval limit, tightening linearly to the end-of-session limit over the last `ramp` (6) intervals.
   Factor skew is available (`kappa_factor`) but off: it costs edge.
4. **Price choice.** We maximise (p - r) x P(win at p), with p at least `min_edge` beyond r. P(win) =
   P(best rival worse than p) x P(customer's hidden limit allows p).
   - The rival term is a weighted Kaplan-Meier survival curve per (product, size) from every
     `on_customer_result`. Our own wins are right-censored at our price; expired RFQs count as "no
     binding rival".
   - The rival model uses the exchange-price frame or the formula frame, whichever has less dispersion.
   - The hidden-limit term is a uniform prior on 0.03-0.30.
5. **Worst-case budget.** RFQs are taken in order of expected profit. An RFQ is quoted only if,
   with every quoted RFQ on that product side filled, the position stays inside the cap: the interval
   limit, or the end limit for the final match.

## Results (round2/experiments_log.md)

- Toxicity layers vs none, field medium, 100 sessions: clean -15 ± 18, light +51, regime +80, slow +124,
  pool +353, heavy +988 per session.
- Replay prices vs the organisers' starter, 60 sessions: medium +83 ± 45, mixed +29 ± 28, smart -28 ± 23.
- Inventory PnL sd is about 200-300 per session; the starter's is about 60.

## Known weaknesses / next

- High variance from unhedged factor exposure (by design: user's no-hedging rule).
- Behind formula-priced rivals ("smart" field): they match our fair value and hedge.
- Hidden limit is a fixed prior; learn it from expiries.
- Parameters (kappa, min_edge, ramp, horizon) only roughly tuned.
