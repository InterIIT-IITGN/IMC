# Shelved: VPIN / flow-alpha / per-customer toxicity layers

Removed from the Round 2 submission on 2026-10-23 at the team's request ("proceed without it for now"). The full
implementation is kept in this folder as `kalp_r2_v6_vpin.py` (= the v6 bot with the layers; `kalp_r2_v3.py`, `v4.py`
and `v5.py` in `round2/strategies/` also contain them). The submitted bot is `kalp_r2_v7.py`.
v7 with its layers removed behaves identically to v6 with `flow_alpha=False, cust_score=False, vpin_widen=0`
(12 paired sessions: PnL difference exactly +0.00).

## 1. What the layers did

All three work on the same observation: customers are anonymous RFQ flow, but we see every RFQ's side and size
(and `customer_id`), win or lose. If some customers know where the price is going, their side predicts the next move.

1. **VPIN** (the problem statement's measure). Per risk factor (A-exposure and B-exposure of each RFQ, weights
   A 1/0, B 0/1, C 2/0, D 0/2, E 2/2) the normalised signed imbalance of one interval's customer flow
   x = sum(side x qty x w) / sqrt(sum((qty x w)^2)). For random flow x ~ N(0,1), E|x| = sqrt(2/pi) = 0.798. An
   exponential average of |x| (decay 0.15) is "VPIN"; the ratio to 0.798 above 1 means flow is more one-sided than chance.
   Use 1: **widening**: floor edge x (1 + 0.5 x excess). Use 2: a **gate** for flow alpha (below).
2. **Flow alpha.** After each interval, `H` = 10 price updates later, regress the factor move y (in units of
   sig x sqrt(H)) on the interval imbalance x, online, with shrinkage (`sxy / (sxx + 25)`). If beta > 0, shift fair value of
   every product by `gate x beta x current imbalance x sig x sqrt(H)` (times the factor weight). That is: lean with
   the flow. Gate = max(linear ramp of the t-stat from 1.0, ramp of VPIN/0.798 from 1.15 over 0.5).
3. **Per-customer markout.** For every RFQ (won or not) record side x (fair move over H updates). A shrunk mean
   per `customer_id` (`sum / (n + 8)`) that is positive and has t > 1 shifts the reservation price against that
   customer's side. Does nothing when ids are anonymous or random per RFQ.

## 2. Findings (simulator only; the toxic situations are OUR assumptions, nobody has told us the live flow is informed)

All numbers: `round2/experiments_log.md` (2026-10-23 sections "toxicity layers", "kalp_r2_v3", "gate sweep", "confirmation on
replay prices"). Field medium, paired against the same bot with the layers off, PnL per session.

| Customers | layers on - off (ungated v2, 60 sessions) | gated v3 default (100 sessions) |
| --- | ---: | ---: |
| clean (uninformed) | -66 +- 39 | -15 +- 18 |
| light | +104 +- 43 | +51 |
| heavy | +1,081 +- 69 | +988 |
| regime (toxic some intervals) | +185 +- 54 | +80 |
| fast (horizon 2) | +132 +- 49 | - |
| slow (horizon 40) | +267 +- 49 | +124 |
| pool (random customer id per RFQ) | +582 +- 54 | +353 |
| anon (ids carry no information) | +581 +- 54 | - |

Ablation, ungated, 100 sessions (clean / light / heavy): flow alpha -91 / +66 / +1,050; customer score -61 / +19 / +367;
VPIN widening alone -10 / -6 / +6. Conclusions:

- **Flow alpha did essentially all the work**, including when ids were useless (pool / anon). It profits by trading
  *with* informed flow instead of just defending.
- **VPIN widening alone is worth almost nothing** (+-10): it is a detector, not a defence. Its value is as the gate.
- **Both learned layers react to noise in clean flow** because any positive estimate moves the price. Cost -66 ungated.
  Gating on significance (t > 1.0, or VPIN > 1.15x random) shrinks it to -15 +- 18 but delays reaction in slow
  regimes (gate t 2.0: slow +23 vs +267 ungated). The gate sweep is the table in the log (t 0.5 / 1.0 / 1.5 / 2.0).
- Without detection a skew-only bot loses 0.6-1.7 per toxic unit at settlement (several times a normal edge) and went to
  about -287 / session in the heavy situation. That is the insurance value. It is worth nothing if flow is uninformed.
- Replay prices (r2_data.csv windows, 60 sessions, v3 - starter): medium +83 +- 45, mixed +29 +- 28, smart -28 +- 23.
- Round 1 evidence (post-mortem): customers were uninformed (side predicted nothing at any horizon, |t| < 1), the
  reason the shelf decision is cheap *if Round 2 customers behave the same*. Check this first in any later round
  (see 4).

## 3. Points context (why it came out of the points bot)

The points objective rewards a steady positive average PnL much more than insurance against a flow type we have no
evidence for. What dominated the points results was the inventory variance (session sd 250-300) and the eligibility
cliff, fixed by `oversub` 0.4, not toxicity handling. Under `points.py --toxic heavy` the v6 bot (with the layers) scored 183 in
the competitive population; the v7 number without the layers is in the log. The layers' clean-flow cost (-15 +- 18) is
small but negative, and a bot without them has less code to fail.

## 4. How to bring it back later / what to test first

- Drop-in: `round2/shelved_vpin/kalp_r2_v6_vpin.py`, parameters `flow_alpha`, `flow_shrink`, `cust_score`, `cust_n0`,
  `cust_mult`, `vpin_widen`, `vpin_decay`, `vpin_gate`, `gate_t` (defaults 25, 8, 1.0, 0.5, 0.15, 1.15, 1.0).
- To measure it: `python round2/sim/run.py BOT --toxic clean;light;heavy --field medium --sessions 100` (paired, same
  sessions), then `python round2/sim/points.py BOT --pop competitive --toxic heavy`.
- **First, check whether the live customers are informed**, using Round 2 data from the live round (`on_customer_result` prices
  and RFQ sides): regress the fair move over 2 / 10 / 40 updates on the interval imbalance and on per-customer
  sides. If |t| < 1 at all horizons (as in Round 1) leave the layers off; if the t-stat is large, re-enable them with the
  gate t 1.0 default and expect +50 to +1,000 per session depending on how toxic.
- Risks seen: gate too slow in slow regimes; alpha shift can be large for a small beta when imbalance is large (cap it
  if re-enabled); the per-customer layer needs stable ids (Round 1 ids were positional; Round 2 ids unknown).
- Replace the pure-VPIN widening with a cap-based approach if wanted: widening alone is ineffective as measured.
