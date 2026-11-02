# Round 4 (products P001-P200, customer types given)

**2026-11-02, Harsh candidate:** `strategies/harsh_r4_v1.py` on `r4_harsh`.
Confirmed competition format: **50 RFQs/interval, 100 intervals/session,
100 sessions, 23 dealers**. Train-only analysis, strategy details and the
linear-versus-quadratic scoring distinction are in
[`explanations/harsh_r4_v1.md`](explanations/harsh_r4_v1.md); all trial tables
are in [`explanations/harsh_r4_results.md`](explanations/harsh_r4_results.md).
The older decisions below are retained as history. The shared final submission
file is preserved.

**Read this first if you work on Round 4.** Decision (user, 2026-11-01): **go in with the same strategy as Round 3 (`round3/final_submission/3089_round3.py`,
`kalp_r3_v2`), aimed at customer volume and orders while keeping average PnL safely positive.** Volume + orders are 50% of the points and the easiest to
win; positive PnL is the eligibility gate. Do not chase PnL rank at the cost of the gate or of volume/orders rank. Scoring: root `CLAUDE.md`
("THE OBJECTIVE IS POINTS"), quadratic PS rule, r = 0 for 1st, P = 1,000 for R4. Deadline 2 Nov 2026 23:59 IST.

## What we did in Round 3 and what it scored

Submission `round3/final_submission/3089_round3.py` (`kalp_r3_v2`); write-up `round3/explanations/strategy.md`, numbers in `round3/experiments_log.md`.

1. **Trend book** on A/B (EWMA of log moves, half-life 20 ticks, +-100 during, +-75 at settlement). The R3 history had persistent drift
   (variance ratio ~3 over a session); the book earned ~+400/session in the sim, ~40x quoting.
2. **Informed-flow tilt**: net signed RFQ flow of the informed ids (FK5S, H3VN, MR8Y) adds a small term (weight 0.01 per RFQ) to the forecast.
3. **Quotes through fair**: fair = settlement formula on the exchange prices of the legs, edge about -0.05 x the product's volatility scale (slightly
   better than fair for the customer) to win most RFQs. Every customer, informed or not, gets this.
4. **Hedge every fill** back to the book target (informed flow is adverse selection only if you hold it; hedged it is cheap volume).
5. **v2 adaptive volume controller**: each customer result names the winner, so the bot counts its own orders and notional and the best eligible
   rival's, and quotes just hard enough to stay ahead (per-unit edge 0.01 -> -0.06 plus a per-order bonus up to -0.3/size); it ignores rivals that give
   away more than ~150/session (they will be ineligible). Why: paying more everywhere loses PnL rank (worth 2x volume or orders); a fixed -0.05 fell to
   1,807 simulated points against volume teams that also run trend books.

**Actual R3 result (PS quadratic rule; `eval/points/scoring_r3.csv`): 4th, 1,193.8 of 2,000** (leader 2152: 1,632.3; organisers' linear table: 4th, 1,497).

| Ranking | Our points | Place (of 23) |
| --- | ---: | --- |
| Net PnL (1,000) | 319.5 | ~11th |
| Customer volume (500) | 457.5 | 2nd |
| Customer orders (500) | 416.8 | 3rd |

Lessons:
- **Volume and orders delivered** (874 of 1,194 points): quote-through-fair plus the controller works.
- **PnL did not.** The sim predicted PnL rank 1 and ~1,900 points; live we were ~11th on PnL. Either the live trend was weaker for us or rivals ran
  stronger trend books. The sim's rival field was our own calibration. Unknown: whether `mean_pnl` in `r3/organiser_scoring_linear.csv` is per session
  or a total (our sim said 250-380 per session; the file shows 3,947). Only aggregates exist for R3 (the zip's `r3/sessions/` is a copy of R2).
- Teams with low PnL but top volume (6522: PnL 2,316, volume and orders 1st) still scored well. PnL only has to be > 0 to unlock 50% of the points.
- Cumulative after R3 (PS rule): 1. 2152 1,836.8; 2. 9786 1,598.2; 3. 7669 1,486.0; **4. us 1,330.5**; 5. 6522 1,316.7
  (`eval/points/cumulative_scores.csv`; regenerate with `python eval/points/official_points.py`).

## Round 4 facts (kit of 2026-10-31 in `r4/`)

- **200 products P001..P200.** `r4/r4_rfqs.csv`: 15,000 RFQs, 300 intervals x 50 RFQs, sizes 2/4/10, 12 customer ids (~8% of the flow each).
  `r4/r4_data.csv`: 3,001 rows, 0.5 s ticks, 10 per interval. Session length and number of sessions for R4 are not yet stated (R3: 10 intervals, 500 sessions).
- Settlement (`r4/r4_settlement_rules.csv`): P001-P030 LAST_PRICE; P031-P200 are linear formulas of other products, many with a constant and/or a
  `rand(lo, hi)` term drawn once per session and unseen until settlement (uniform; use its mean for fair value). P132 has rand(-776, 777). Formulas
  chain (e.g. P031 -> P034 -> P050 -> P069), so resolve them down to P001-P030 legs first.
- Limits, fees, penalties per product: `PRODUCT_SPECS` in `r4/r4_exchange.py`. Base products P001-P030: 50 end / 100 during, fee 0.01, penalty 0.5-2.0
  per unit. Formula products have tighter limits (5-25 end, 10-50 during), fees 0.01-0.05, penalties up to ~21 per unit. Same two-tier check as R2/R3
  (interval boundary and settlement; exchange trades past the interval limit are rejected; customer fills may exceed limits). Read the live
  `market["products"]`, do not hard-code.
- **Customer types are given** (`r4/r4_participant.py` `CUSTOMER_TYPES`): smart AU3P, WX2F, ZE1K (price tends to move their way after an RFQ, filled or
  not); dumb CJ4N, DQ2W, RT3B (price tends to move against them); normal GY8M, HV6S, KM7Q, NB5T, PL9D, SF7C. This replaces the R3 detective work.
- Organisers' check: `python r4/r4_demo.py --bot FILE --check-only`; starter `r4/r4_participant.py`. Submission name `<team>_round4.py`, here `3089_round4.py`.
- Scoring: all three rankings need positive average PnL; volume and orders also need at least one customer trade (root `CLAUDE.md`).

## Plan for Round 4 (open; tick off as you go)

- [ ] **FIRST, before choosing the market-making strategy: analyse the behaviour of the first 30 assets (P001-P030) in `r4/r4_data.csv`.** They settle at
      last price and every other product is built from them, so their dynamics drive everything. Measure per asset: volatility, drift / variance ratio
      (trend or mean reversion, as in `round3/analysis/prices.py`), EWMA-momentum t-stat, cross-asset correlations, lead-lag, and how the RFQ flow
      (esp. the smart / dumb customers) relates to later moves. Write the findings to `round4/analysis/` and `round4/experiments_log.md`, and let them
      decide whether a trend book is kept, how wide the quotes are and how fills are hedged.
- [ ] Resolve all 200 settlement rules to P001-P030 legs (with rand() means) -> fair value of every product from the exchange prices of the legs.
- [ ] Port `kalp_r3_v2` to the 200-product world: quote-through-fair edge scaled per product, hedge each fill into the legs, respect per-product limits
      (small limits on the formula products: size inventory and hedges to them; their penalties are large).
- [ ] Use the given customer types: smart customers are adverse selection (hedge their fills at once, or quote them wider only if it costs no rank);
      dumb customers are positive-edge flow (win them for volume); normal customers are plain volume.
- [ ] Keep a trend book only if the R4 history shows drift (re-run the R3 variance-ratio / EWMA test on P001-P030 in `r4/r4_data.csv`); otherwise rely
      on edge from fair plus hedging and keep PnL > 0 through the cheapest-edge flow. Mind the margin: live R3 PnL was far below the sim.
- [ ] An R4 simulator (`round4/sim/`, adapt `round3/sim/`) and a points evaluator with volume-team rival populations; evaluate by points, not PnL.
- [ ] Pre-flight with the organisers' demo, copy to `round4/final_submission/3089_round4.py`, log experiments in `round4/experiments_log.md`.
