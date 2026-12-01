# Round 8 EDA, with R6 and R7 alongside

Kit pulled from Drive 2026-11-23 (`r8/`). `rfq/`, `kit/`, `examples/`, `PARTICIPANTS.md`, `README.md` are byte-identical to the
R7 import. New at the top level: `common-guidelines.txt` (organisers' advice for Rounds 7-9). Also pulled: `r7/scoring.csv`,
`r7/cumulative_scores.csv` (R7 results; `r7/sessions.zip` is too large to download). Scoring: **quadratic PS rule** (the
organisers' R7 table already uses it: 1st on PnL gets the full 2,500).

Scripts:
- `python round8/analysis/compare_r7_r8.py [r6 r7 r8] [specs formulas prices rfqs customers signal events]` (R7's EDA, any rounds)
- `python round8/analysis/horizon_r8.py [r6|r7|r8]` (customer horizon at 0.5 s resolution, per-customer accuracy)
- `python round8/analysis/r6_vs_r7_results.py` (our official results by ranking), `round8/analysis/r7_whatif.py` (re-score R7)

## 1. Why R6 went better than R7 (official tables)

| | R6 | R7 |
| --- | ---: | ---: |
| place / points | **3rd, 3,381** | **5th, 3,008** |
| eligible teams | 12 of 23 | 18 of 23 |
| our mean PnL (rank) | 106.2k (3rd) | 52.8k (8th) |
| PnL leader | 8511 144.1k | 5709 95.6k |
| our notional (rank) | 496M (9th) | 1,161M (4th) |
| our orders (rank) | 176k (6th) | 392k (5th) |
| points PnL / vol / orders | 2,084 / 532 / 766 | 1,210 / 945 / 853 |

- **The R7 loss was PnL.** Our flow went up 2.3x as planned (+413 volume points, +87 orders points), but our PnL halved
  (0.50x) while the field's rose (median 1.29x for teams positive in both). PnL rank fell from 3rd to 8th: −874 points.
- R7 what-ifs (our row replaced, PS rule): PnL **75k with our R7 flow = 4,086, 1st**; R6 PnL 106k + R7 flow = 4,298, 1st; our
  R7 PnL with the leader's flow = 3,710, 2nd; 40k PnL with 1.5x flow = 2,984, 5th. A PnL step is worth more than a flow step.
- R6 was easier for PnL: 11 teams were negative, so ranking was among 12, and the PnL ranks below us were weak.
- Without `r7/sessions.zip` we cannot split the R7 PnL drop into flow cost vs book/exchange PnL. The R7 sim promised
  ~16-20 % PnL cost for 2x flow; the live drop was 50 %. The R6 bot (kalp_r6_final) and the R7 bot (Harsh/Sayeed architecture)
  are different, so the change of bot is the main suspect, not flow alone.

## 2. Unchanged in R8

- Rules, engine, demo, starter bot: identical except names (`K` -> `M`), the RFQ cap and the hidden settings.
- 50 independent + 250 formula products, 400 intervals, settle at fair 1 interval after the close, 10 breaches, max_risk = 3x
  session limit, max-risk penalty = 5x breach penalty, 50 groups of 3 (net, limit 50 / max_risk 150), no `rand()` terms.
- Prices: Gaussian random walks (interval sd ~105 bps indep, kurtosis 3, lag-1 ≈ 0, cross-corr ≈ 0, no common drift: t = −0.08).
- Formula gap 1.77 bps mean |gap| (R7 1.71, R6 1.8), same AR structure: still below the fee.
- RFQ sizes 2/4/10 equally likely, BUY 50 %, share per product uniform. Pure sign model for informed customers.
- Events: all on independent products, 10-interval windows, customers do not foresee them (net side before ≈ 0).

## 3. Different (R6 / R7 / R8)

| | R6 | R7 | **R8** | Consequence |
| --- | --- | --- | --- | --- |
| Product ids | A | K | **M001-M300** | new `RULES`, `VOL_BPS`, `ROSTER` in the bot |
| **Customer horizon** | 5 (peak exactly 50 rows) | 4 (40 rows) | **6 intervals (peak exactly 60 rows)** | `horizon=6` in bot, sim, learner |
| `MAX_RFQS_PER_INTERVAL` | 300 | 280 | **320** | history mean 168/interval (R7 137): +23 % RFQs |
| Customer notional / interval | 405k | 437k | **739k** | 1.7x R7 (more RFQs, deeper formula prices) |
| **Fee rate** | 2 bps | 2 bps | **2.5 bps** | every exchange trade and the book's gain threshold |
| **Impact half-life** (indep median) | 12.8 s | 11.2 s | **16.8 s** (formula 15.9) | impact fades slower: fade trades take longer, our own impact persists |
| Liquidity (indep median) | | 7,220 | 7,085 | same; d2 median 6,670 (R7 3,330) |
| Formula depth | max 6 | max 8 | **max 7** (d1 130, d2 55, d3 33, d4 14, d5 11, d6 6, d7 1) | |
| Expanded weight sum | max 49.5 | max 61 | **max 97.9** (mean 7.4) | formula prices up to 12,310 |
| Formula penalties | breach max 39.8 | 69.3 | **123.1**; max-risk max **615** | one max-risk unit on the worst product costs ~615 |
| Formula limits | | d2 median 5 | d2 median 10 | slightly more room on d2 |
| Events (history) | 7, mean_abs 0.62-1.50 % | 6, 1.16-1.45 % | **7, 0.53-1.48 %**; realised −3.2 % on M010 | smaller announced means, one 2.2x outlier |
| Demo stand-in config | | horizon 3 | horizon 3, events 0.5-1.5 % | made up; do not fit to it |

## 4. R8 roster (accuracy at the 6-interval move, 60 rows; n ≈ 4,150 each, se ≈ 0.0078)

| Type | Customers (accuracy, 1st / 2nd half) |
| --- | --- |
| smart | **EL5P 0.568** (0.577 / 0.560), **WL2X 0.567** (0.565 / 0.568), HL4I 0.556 (0.548 / 0.563) |
| dumb | **FI8G 0.441** (0.435 / 0.448), **MH8G 0.441** (0.440 / 0.443), WC5L 0.454 (0.466 / 0.441) |
| neutral | XA9V 0.510, KY0S 0.509, VC9Y 0.507, MF4H 0.498, QN1N 0.496, MM8M 0.490 (all \|z\| < 1.3) |

Edges slightly stronger than R6/R7 (smart 0.556-0.568 vs R7 0.536-0.561). Edge is flat in |move| (sign model), and about equal
across sizes 2/4/10. Aggregated weighted-flow signal: corr 0.070 at h5 (R7 0.061, R6 0.073), 0.069 at h8, so it stays useful longer.

R6 for reference: smart UU9Y 0.559, FR3J 0.557, CJ2K 0.537; dumb CE3M 0.434, TJ3G 0.435, TN8B 0.451; horizon exactly 5.

## 5. Porting the R7 bot to R8 (`round7/final_submission/3089_round7.py`)

1. `RULES` (from `r8/r8_settlement_rules.csv`), `VOL_BPS` (first half of `r8_data.csv`), `ROSTER` (table above, first-half fit).
2. `horizon=6` (constructor default; the learner, signal gate and E|move| all use `self.h`).
3. Fee and half-life are read from `market["products"]` (`fee_rate`, `impact_half_life`): check the defaults (0.0002, 10.0) are
   only fallbacks. 2.5 bps raises the book threshold; slower decay changes the value of re-sending lots and the fade.
4. Timing at 320 RFQs and depth 7 / 24 legs; `python r8/r8_demo.py --bot FILE --rfq-mode max`.
5. Sim: `round6/sim/` with an `r8` round (kit loader prefix `M`, `rfq_max=320`, horizon 6, roster).
6. Given section 1: tune for PnL first. Flow points are worth less than PnL rank unless PnL holds.
