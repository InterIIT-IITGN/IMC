# Round 4 experiments log

## 2026-10-31: Round 4 simulator and arena (`round4/sim/`, `round4/arena/`)

Built from round3/sim + round3/arena; no edits to `rfq/`, `r4/`, `round3/`. Files and commands: `round4/sim/README.md`, `round4/arena/README.md`.

Facts established while building it (data: `r4/r4_data.csv`, `r4/r4_rfqs.csv`):
- RFQ product mix is nearly uniform over P001-P200 (chi2 261 on 199 df, counts 52-111, mean 75); 12 customers with equal shares, independent of
  product (chi2 2339 on 2189 df); side 50/50; sizes 2/4/10 equal; 50 RFQs in each of 300 intervals.
- P001-P030: independent (cross-corr 0.000 +- 0.018), per-tick log sd 0.0020-0.0047, per-interval dollar vol 0.4-2.7. Formula products: exchange price
  = formula with rand at its mean + AR(1) gap, phi 0.931, gap sd median 0.42 (up to 12.7 for P132), gap mean 0.003: the exchange price does not reveal the draw.
- Smart/dumb effect on the fair value (resolved formulas) after an RFQ, in tick-sd per sqrt(tick): smart +0.023 (10 ticks), +0.029 (20), +0.047 (30, t 2.8),
  +0.037 (50); dumb -0.018, -0.020, -0.023, -0.045 (t -2.7); normal ~ +0.01. About 0.05-0.1 of a per-interval sd after 30 ticks, so `default` impact = 0.08.
- Local `rfq/settlement.py` cannot parse `rand()`: `python r4/r4_demo.py` fails on the kit's rules file with this repo's `rfq/`. The organisers' check works with a rules
  file where rand(lo, hi) is replaced by its mean (the tests do this).
- **Exact agreement with the organisers' demo exchange** (replay window 0, seed 42, 6 intervals, rand = mean): no-hedge bot PnL -14028.1445 both, 294 customer trades,
  penalties 14,173.60; flatten bot 343.3498 both, 261 exchange trades, fees 52.16. The final hedge window is 3 price updates after the last match.
- Penalties dominate unmanaged inventory: small-limit formula products (end limit 5, penalty up to 84 per unit) cost a lone no-hedge dealer ~12,000 per 6-interval session.
- With `abs` hidden limits (0.05-0.25 price units, as r4_exchange.py) quotes must sit within ~0.25 of the *exchange* price: formula-priced rivals win almost nothing on
  formula products (gap sd 0.4). Rivals therefore get a `base_cap` option; whether live limits scale with price/vol is unknown, so both modes are in the arena (`--limits abs,vol`).
- Speed: 0.1 s per session (tiny bot + 22 rivals), tests 2 s (+70 s with `--demo`).
- Sanity baseline (tiny_bot, exchange +- edge): edge 0.01 with flatten wins ~190 of 500 RFQs and loses ~110-160 per session (hedge fees 0.01-0.05 per unit exceed the edge);
  edge >= 0.03 wins nothing against the competitive field; no-flatten edge 0.02 earns ~188 points (eligible, mid-table).

Assumptions to revisit: customer type magnitude, rival populations and side-book scale (`--income`), hidden-limit scale, intervals per session (R4 not stated).

## kalp_r4_v1 / v2 (bot) results, sim (4 pops x synth/replay x abs/vol limits, income 1500, solo runs via round4/arena/solo.sh)
- No trend in P001-P030 (VR ~1.1): trend book dropped. Fair = settlement formula on legs (rand at mean). Edges in per-tick price-sd units.
- v1 (arb_frac 0.5): 1819 pts, vol/orders rank 1. Without the gap arb: 0 pts (quote-through-fair loses PnL; the arb is the PnL gate).
- arb_frac 0.8: 1982 (worst cell 1917); 1.0: 1979; smart/dumb edge tweaks, hedge band tweaks: no change at saturation.
- Stress (strong customer impact, 20 intervals, income 3000, all pops): v2 2000 / 2000 worst.
- v2 = v1 with arb_frac 0.8 = round4/final_submission/3089_round4.py. Caveat: sim rivals and hidden-limit scale are guesses; PnL rank depends on rivals' arb.

## Validation fix (2026-11-01): train-only fits, two arena modes
Raj's review: a simulator fitter that uses the whole history includes the reserved holdout. Ours did too (fit_prices, RFQ mix, bot SIG constants). Fixed: all fits use rows 0-1800 (`round4/DATA_POLICY.md`, `sim/splits.py`); arena `--mode synthetic|holdout` (holdout = rows 2401-3000 + real RFQs, <= 59 intervals); `sim/synth_gen.py validate` shows synthetic vs train vs holdout statistics (tick sd corr 0.995 vs holdout, gap phi 0.926 vs 0.927, kurtosis 3.03 vs 3.04). kalp_r4_v2 after refit: competitive pop, 8 sessions: synthetic (100 intervals) 2000 pts, holdout (59 intervals) 2000 pts, volume and orders rank 1. Earlier results used all rows and predate this.

## Arena comparison with Raj's bots (train-only fits)
See `round4/arena/results/RESULTS.md`. Head-to-head v4 beats kalp_r4_v2 (1,995 vs 1,835; PnL +37%, orders 1.3-2x); solo both 2,000 in all cells. v3/balanced: ~860/810 points.

## 2026-11-02: Harsh R4 v1, branch r4_harsh

User-confirmed format: 50 RFQs per interval, 100 intervals per session, 100
sessions, 23 teams. New production candidate: `strategies/harsh_r4_v1.py`.
No shared final-submission replacement. Train rows 0-1800 only; reserved test
data excluded from fitting, selection and candidate evaluation.

Scoring audit: the attached R3 results use the PARTICIPANTS.md linear rule,
not the quadratic rule favored by the older repository notes. The scorer
reproduces every R3 total to rounding, including 3089's 1,497.04. Both rules
are retained in every new report; actual linear points are the primary target.

Fresh train analysis: root volatility 0.0020-0.0046/tick, negligible average
cross-correlation, weak aggregate momentum/customer markouts, median formula
gap phi 0.933 and gap SD 0.423. Exact public rule compilation includes primitive
shock sharing and unrounded coefficients. Integer portfolio optimization
combines basis alpha, base-factor risk, hidden settlement risk and turnover fees.

Training screens (separate candidate runs, paired seeds, 100 intervals each):

| Screen | Variants | Sessions each / total | Finding |
| --- | ---: | ---: | --- |
| Inventory | 12 | 8 / 96 | h12, risk .0001 gave best mixed-field points with lower dispersion |
| Quote reference / size | 12 | 6 / 72 | 50/50 reference improved the PnL/flow trade-off |
| Real-book funding finalists | 12 | 4 / 48 | Aggressive funding fell to PnL ranks 4-9 and lost points; .2 funding scored 1,956.52 |
| Cash per order | 10 | 4 / 40 | Cash 8/order, zero vol-scaled order bonus reached 2,000 in all components |
| Cross-field confirmation | 8 | 3 x 2 fields / 48 | Selected candidate won both fields overall: 2,000 adversarial, 1,608.70 self-play |

All tried settings and 23-team leaderboards are in
`analysis/harsh_r4_evidence/*.json`. Source snapshots are hash-matched to all
five training reports. Mixed-field side-income assumptions are explicitly
disclosed and excluded from final evidence; adversarial/self-play rivals earn
their PnL from actual trades. Confirmation alternatives include higher/lower
risk, shorter horizon, raw/no learning, flow alpha and stronger shock protection.
Flow increased synthetic PnL but not points and had weak historical support;
the production default keeps it disabled. Normalized learning keeps more
profit and notional buffer than raw/no learning when linear points tie.

Frozen parameters and SHA are in `analysis/harsh_r4_evidence/freeze.json`.
Seven contract tests pass; organiser preflight passes with zero warnings using
temporary rand-mean rules and training prices, because the kit parser cannot
read rand(). Stochastic evaluation retains actual shared random draws.
Frozen verification uses seeds starting at 31000, disjoint from tuning.

Early single-session smoke checks (not used as performance estimates): seed
1101, initial defaults, 100 intervals, candidate/Raj v4/Kalp v2 plus 20 generic
rivals gave PnL 144,796.99 / 78,848.01 / 59,510.57 and 2,786 / 1,477 / 326 fills.
Seed 9901, normalized learner, h12/risk .0001/zero seed budget in the actual-book
adversarial field gave candidate PnL 117,862.19 and 718 fills, exposing the need
to buy cheaper orders rather than just subsidize volatility. These probes are
training diagnostics; frozen verification uses neither seed.

### Final refinement and independent verification

The first frozen prototype scored 2,000 in the standard 100-session field, but
only 1,369.57 against cash-subsidy copies. Kept the failed result and source in
`analysis/harsh_r4_evidence/v0_frozen_verification.json` and
`frozen_v0_candidate.py`; it became development evidence for redesign.

Additional paired screens, always 100 intervals/session:

| Screen | Variants | Total sessions | Outcome |
| --- | ---: | ---: | --- |
| Affine cash/volatility clearing model | 9 | 54 | Hard-field points improved to 1,565.22, still 3rd |
| Complete-bid allocation / lower book risk | 6 | 24 | Allocation increased fills and notional; lower risk aversion added dispersion without better points |
| Product/side/exact-size clearing cache | 4 | 16 | Hard-field second place, 1,586.96 |
| Allocation notional priority | 3 | 12 | Priority 3 won both fields: standard 2,000; hard cash-copy 1,652.17 |

Final frozen parameters: risk .0001, horizon 12, subsidy_cash 8, subsidy_volume
.4, subsidy_order 0, funding fraction .4, auction_pad 1, 50/50 reference, affine
and local learning, complete-bid allocation, notional priority 3, basis guard
enabled, no flow/trend forecast. All source snapshots match their run hashes.

Harness correction: the old `gap_mult=0` removes innovations but retains fitted
mean gaps. Kept this as `static_gaps` and separately implemented `zero_basis`
for the true zero-gap diagnostic. Normal generator parameters are unchanged.
The source guard withdraws quotes and flattens when no formula gap covers three
one-way fees. It abstains with PnL 0 in the true zero-basis cell.

Fresh final verification: 188 sessions, seeds beginning 61000, all disjoint from
calibration. Standard 100-session/500,000-RFQ round: **2,000 linear and quadratic
points**, component ranks 1/1/1, mean PnL **129,441.84**, 1,985.98 fills/session.
No penalties, rejects, crashes or timeouts across all 188 sessions; maximum
callback 91.96 ms. Cash-copy diagnostic: **joint first on linear points** at
1,608.70 (three-way tie), second on quadratic points. Strong-customer, vol-limit,
double-volatility and development-replay cells finish first overall on linear
points. Material weaknesses are retained: quarter-gap regime 6th at 1,347.83;
static-gap regime mean PnL −212.63 (12 sessions, SE 463.62).

Post-freeze activity-budget ablations: 24 paired runs. Linear points did not
improve, and small-gap quadratic points fell despite higher PnL. Rejected the
change and kept the frozen file unchanged. This is why the final budget does
not automatically shrink with gap amplitude. All data fitting remained within
rows 0-1800; independent audit exactly reproduces every generator parameter from
that prefix. The provided reserved holdout was not used for fitting, selection
or candidate evaluation. Full results: `explanations/harsh_r4_results.md`.

## 2026-11-02: bhavay_r4_bot (Harsh's engine + online gap persistence), branch bhavay_r4
Pulled `r4_harsh`, `raj_r4`, `kalp_r4` and compared them: every cross-evaluation ranks `harsh_r4_v1` first (about 2x the PnL of the Kalp and Raj bots; Raj's arena 2000 / 2000 / 2000 in all three populations).
Measured: Harsh's book uses 95% of the formula products' interval limits on average, so more capacity is not available; PnL is bounded by limits and reversion speed.
Added `adapt_phi` (pooled online AR(1) estimate of the gap persistence, shrunk to the training value, shift capped +-0.15). Paired over 24 sessions: no difference on training dynamics (-51 +- 255);
random walk: +299 orders (t 8.3) and 1971 vs 1824 points but PnL -1,193 +- 829 and a worse worst session (-1,053 vs -374); slow: +214 orders, PnL +961 +- 720 (n.s.); fast: PnL +2,810 +- 536 (t 5.2). Mixed, not uniformly better. Details and tables: `round4/explanations/bhavay_r4_bot.md`.
`evaluate_harsh_r4.py` now reads the candidate from `R4_BOT` and has stresses `phi_walk`, `phi_slow`, `phi_fast`. The phi_slow cell (PnL rank 14 for both bots) is an open weakness.

## 2026-11-02: bhavay_r4_v2 (quadratic rule primary)
Spend sweep on the Harsh engine (adversarial field, 16 sessions per cell, seed 73000): quadratic points by `spend_fraction` 0.1 / 0.2 / 0.3 / 0.4: slow gaps 1592 / 1640 / 1640 / 1319, small gaps 1673 / 1708 / 1791 / 1834,
default 1917 / 2000 / 2000 / 2000, heavy 1832 / 1834 / 1834 / 1834. Chose 0.3 (mean 1877 vs 1831, worst 1640 vs 1319). Risk aversion 1e-4 -> 3e-6: +2-4% PnL, no gain in points. Short sessions (10, 30 intervals): 2000.
Fresh-seed confirmation (76000+, 20 sessions): v2 (spend 0.3 + adaptive phi) mean 1879 / worst 1612 vs Harsh 1846 / 1371. Cash-clone field: 0.3 -> 1345 vs 0.4 -> 1325.
Data (train rows): gaps independent AR(1) per product, no information about leg moves. One 6.8 s machine stall stopped six sessions of one cell (rerun). Write-up: `round4/explanations/bhavay_r4_v2.md`.

## 2026-11-02 bhavay_r4_v3 vs Harsh, Raj hx and Raj V6 (quadratic rule)

First six regimes (adversarial field, 12 sessions, seed 81000): v3 and hx 2000 everywhere, Harsh mean 1708 (worst 988), v2 1767,
V6 1947 (worst 1682, slow gaps). v3 vs hx PnL: slow gaps 80.7k vs 67.5k, non-reverting 31.2k vs 10.6k (worst session -10k vs -43k).
Candidate D (risk 3e-5) lost PnL in small gaps and heavy volatility; spend .4 matched .3.
Harder run (10 sessions, seed 84000): zero gaps all four 0 points; 10-interval sessions Harsh 2000, V6 1874, hx/v3 1834;
clones_cash Harsh 1283, hx 1382, v3 1266, V6 2000; selfplay 1342 / 1300 / 1318 / 2000; vol limits and elite 2000 for all.
Twelve-cell means: v3 1702, hx 1710, V6 1796. Conclusion: v3 ~ hx; V6 is stronger in crowded rival fields, v3 in slow/non-reverting
gaps. Details: `round4/explanations/bhavay_r4_v3.md`. Bot file unchanged.
