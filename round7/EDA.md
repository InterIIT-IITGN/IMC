# Round 7 EDA: what is different from Round 6

Kit pulled from Drive 2026-11-15 (`r7/`, updated `PARTICIPANTS.md`). `rfq/`, `kit/`, `examples/` are byte-identical to the R6 import.
Script: `python round7/analysis/compare_r6_r7.py [specs formulas prices rfqs customers signal events]` (R6 and R7 side by side,
same methods as `round6/analysis/`). Scoring: **quadratic PS rule as always**; the linear table in `PARTICIPANTS.md` is ignored.

## Unchanged

- Rules engine, demo, starter bot, exchange code: identical to R6 except names (`r6` -> `r7`, `A` -> `K`) and the RFQ cap.
- 50 independent + 250 formula products, 400 intervals, 1,000 sessions, 10 breaches, settle 1 interval after close.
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
