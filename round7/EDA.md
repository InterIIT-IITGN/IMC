# Round 7 EDA: what is different from Round 6

Kit pulled from Drive 2026-11-15 (`r7/`, updated `PARTICIPANTS.md`). `rfq/`, `kit/`, `examples/` are byte-identical to the R6 import.
Script: `python round7/analysis/compare_r6_r7.py [specs formulas prices rfqs customers signal events]` (R6 and R7 side by side,
same methods as `round6/analysis/`). Scoring: **quadratic PS rule as always**; the linear table in `PARTICIPANTS.md` is ignored.

## Unchanged

- Rules engine, demo, starter bot, exchange code: identical to R6 except names (`r6` -> `r7`, `A` -> `K`) and the RFQ cap.
- 50 independent + 250 formula products, 400 intervals, 1,000 sessions in the kit (**live: 100 sessions**, organisers via the user 2026-11-17), 10 breaches, settle 1 interval after close.
- Prices: Gaussian random walks, 10 rows (0.5 s) per interval, interval sd ~105 bps (indep), no momentum (lag-1 ≈ 0,
  variance ratios ≤ 1), cross-correlation ≈ 0. The R6 history had a common downtrend (t = -2.8); R7 has none (t = +0.5).
- Formula gap 1.7 bps mean |gap| (R6 1.8), same AR structure (lag-1 row 0.93, lag-1 interval 0.48): still below the fee.
- Fees 2 bps everywhere; independent limits 50/100/150; max_risk = 3 x session limit; max-risk penalty = 5 x breach penalty.
- 50 groups of 3 formula products sharing an independent leg, net measure, limit 50 / max_risk 150.
- Events: 6 in the history, all on independent products, 10-interval windows, customers do not foresee them.
- Customer sizes 2/4/10 equally likely, BUY ≈ 50 %, RFQ share per product ∝ uniform (16.8 % on independent products).
- Customer model: 3 smart, 3 dumb, 6 neutral, pure sign model (agreement flat in |move|), stable across halves.

## Different

| | R6 | R7 | Consequence |
| --- | --- | --- | --- |
| Product ids | A001-A300 | **K001-K300** | `RULES_R6` in our bot matches nothing -> bot falls back to **no formulas at all** (every product treated as independent). Must ship `RULES_R7`. |
| `MAX_RFQS_PER_INTERVAL` | 300 | **280** | history mean 137/interval (R6 158), 13 % less flow |
| **Customer horizon** | 5 intervals (peak at exactly 50 rows) | **4 intervals (peak at exactly 40 rows)** | `horizon=5` in the bot, sim, learner and book controller must become 4 |
| Customer ids | UU9Y FR3J CJ2K / CE3M TJ3G TN8B | **all 12 new** | roster below; `ROSTER_R6` gives nothing in R7 (new ids get the weak 0.5 prior) |
| Formula depth | max 6 (d1 144, d2 58, d3 29) | **max 8** (d1 140, d2 49, d3 20, d4 19, d5 12, d6 7, d7 2, d8 1) | more deep products; ~13 % of RFQs on depth ≥ 4 (R6 6 %) |
| Indep legs per formula | mean 4.1, max 15 | mean 4.9, **max 24** | expanded weight sum up to 61 (R6 49.5), formula prices up to 6,926 (R6 3,977) |
| Formula limits | 74 products at 5 / 25 at 75 | **84 at 5**, 60 at 25 | d2 median now limit 5 / max_risk 15 / liquidity 3,330 (R6: 10 / 30 / 6,670) |
| Formula penalties | breach max 39.8, max-risk max 199 | breach max **69.3**, max-risk max **346** | one max-risk unit on the worst product costs ~350 |
| Liquidity grid | formula only {3330, 6670, 10000, 13300, 16700} | 7 formula products off-grid (3,340-4,790) | read `liquidity` from `market["products"]` (we do) |
| Half-lives | indep median 12.8 s | indep median 11.2 s, formula 10.3 s | slightly faster decay |
| Informed accuracy | smart 0.537-0.559, dumb 0.434-0.451 | smart 0.536-0.561, dumb 0.435-0.457 | same strength; edge by size flatter-weaker in R7 (q10 0.034 vs 0.055) |
| Aggregated weighted-flow signal | corr 0.073 at h5 | corr 0.061 at h5, 0.060+ at h4 | similar; projected formula flow adds less on independents (0.067 vs 0.090) |
| Events | mean_abs 0.62-1.50 %, one realised -5.5 % | mean_abs 1.16-1.45 %, realised 0.82-1.87 % | larger announced means, no outlier in the sample |

## R7 roster (agreement with the 4-interval move, 40 rows; n ≈ 3,400 each, se ≈ 0.0085)

| Type | Customers |
| --- | --- |
| smart | **VE4H 0.561**, XC0Y 0.541, YW1W 0.536 |
| dumb | **GW3U 0.435**, VS9Y 0.446, GN9K 0.457 |
| neutral | UA9J 0.519 (z 2.3, borderline), FO6W 0.504, OY0D 0.501, TC6O 0.494, UK4Z 0.494, LG9T 0.492 |

## What to change before R7 (porting the R6 final bot) — done 2026-11-15, see `README.md` / `experiments_log.md`

1. `RULES_R7` from `r7/r7_settlement_rules.csv` (depth 8: check the parser/expansion and the per-call timing at 280 RFQs).
2. `ROSTER_R7` (table above), `horizon=4` (bot, `profile_lags` prior, book controller, flow budget; sim `market6`/`engine6`).
3. Sim: load `r7` kit/history (`kit6.load_kit(folder, prefix)`), `rfq_max=280`, new roster and horizon; re-tune flow share / budgets.
4. Pre-flight of the unchanged R6 bot on the R7 demo passes (334 quote-through-fair warnings by design, R6 gave 348), so the
   plumbing works; the losses come from points 1-2.

## Short and long windows (2026-11-17, `python round7/analysis/multiscale.py [--round r6]`)

Tick (0.5 s) to half a session, R7 history (R6 in brackets where it differs). Smart = VE4H/XC0Y/YW1W, dumb = GW3U/VS9Y/GN9K.

- **Prices are a random walk at every scale.** Tick-return autocorrelation |ρ| < 0.01 at lags 1-10; variance spread evenly
  over the 10 ticks of an interval (0.097-0.102 each). Variance ratios fall at long horizons (0.79 at 40 intervals, 0.24 at 150)
  but a random-walk null with the same estimator gives the same numbers (0.78, 0.24): **no trend and no mean reversion.**
  Whole-history drift z: mean +0.07, sd 0.94; first-half vs second-half return correlation +0.02.
- **Customer information is a linear ramp over the horizon, then flat.** Signed markout after an RFQ (bps, se in brackets):

  | ticks (intervals) | 1 (0.1) | 5 (0.5) | 10 (1) | 20 (2) | 30 (3) | 40 (4) | 60 (6) | 100 (10) | 300 (30) |
  | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
  | smart | +0.2 | +1.1 | +2.4 | +6.2 | +9.1 | **+12.3** (1.6) | +12.5 | +11.8 | +6.9 (4.7) |
  | dumb | −0.7 | −1.5 | −2.6 | −7.3 | −10.3 | **−13.8** (1.6) | −15.1 | −13.7 | −17.9 (4.6) |
  | neutral | −0.2 | 0.0 | +1.0 | +0.3 | 0.0 | +0.3 (1.1) | +0.8 | +0.2 | −3.0 (3.3) |

  Only ~20 % of the move has happened one interval after the RFQ. Nothing reverses afterwards (R6: the same shape over 5 intervals,
  smart +16, dumb −16). Customers do not chase past moves (pre-RFQ return within 1-2 se of 0). Edge is larger on independents
  (+26 / −23 bps) than on formula products (+9.5 / −12), and roughly the same across sizes 4 and 10 (q2 smaller, noisy).
- **Aggregated flow signal** (smart +1, dumb −1, × size): correlation with the forward return peaks at h = 4 (0.077); the slope rises to
  1.8 bps/unit at h = 4 and stays there (increment after h = 4: +0.05 at h5-8, −0.2 at h15-30, noise). Stacking lags for the next-4
  return: lag 0 +1.81 (t 9.6), lag 1 +1.58 (t 8.3), lags 2-3 +0.85 (t 6.4), lags 4+ ≈ 0. That is exactly what the ramp implies
  (an RFQ from k intervals ago has (4 − k)/4 of its move left) and what the bot's flat 4-lag profile prior assumes. The R7 lag 16-31
  coefficient (+0.15, t 3.2) does not replicate in R6 (+0.04), so it is noise.
- **Stable over the session.** By quarter, smart agreement 0.541-0.559, dumb 0.439-0.451, type shares 25/25/50 %; each customer's
  agreement in 75-interval windows stays on its side of 0.5. RFQ counts per interval are iid (lag-1 autocorr −0.05, no trend).
- Consequence for flow: at the horizon a dumb fill is worth ≈ +14 bps to the dealer, a neutral fill ≈ 0, a smart fill ≈ −12 bps,
  against customer limits of 3-25 bps of fair and a 2 bps exchange fee. Neutral flow at a zero margin is free volume in expectation
  (it only adds variance, and we are far from the eligibility cliff); dumb flow can be priced through fair and still pay.
