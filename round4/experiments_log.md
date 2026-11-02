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

## Parameter search on the Harsh-style bot (2026-11-02)
Details and numbers: `round4/arena/results/grid/README.md`. Defaults sit on a plateau; the tuned volume variant (+17% orders, +35% notional, -9% PnL solo) loses to the defaults in a shared arena, so the defaults are kept. Final submission folder: `round4/final_submission_harsh/` (pre-flight passes).
Shared arena, 4 candidates (defaults / tuned / v5 / kalp_r4_v2), 6 cells: v5 1,904, defaults 1,852, tuned 1,728, kalp_r4_v2 1,525 points; defaults first on orders, v5 first on volume and PnL.
