# Round 2 experiments log

Every run on `round2/sim/run.py`, synthetic prices unless stated; paired = same sessions (seeds 1..N).
Numbers are mean PnL per session ± standard error. Newest at the bottom.

## 2026-10-23: baselines

**Organisers' starter (`kit/r2_participant.py`, edge 0.10 off the exchange price, flattens every fill), 60 sessions:**

| Field | PnL | Edge/unit | Units/session |
| --- | ---: | ---: | ---: |
| none | 385 ± 10 | 0.105 | 3,850 |
| medium | 105 ± 8 | 0.105 | 1,150 |
| wide | 270 ± 10 | 0.105 | 2,750 |
| tight, r1 | 0 | n/a | 0 (never wins) |
| smart (formula-priced rivals) | 66 ± 13 | **-0.050** | 700 (adversely selected by the gap) |
| mixed | 16 ± 3 | 0.050 | 145 |

Takeaway: an exchange-priced quoter loses edge against formula-priced rivals (it wins exactly when the
gap is against it). A hedger has very low variance (se ~10 at 60 sessions).

## 2026-10-23: kalp_r2_v1 (formula fair, sample-based win model, product skew kappa 1.2, no hedging)

Mean below the starter in "none" and "wide" (it underprices: the win model recorded our own wins as
"rival one tick worse", which drags prices down), roughly level in tight/medium/mixed. Inventory PnL
mean ~0 as expected, **sd ~200-300 per session** (max |position| ~35 per product). The cost of not hedging is
variance, not mean.

## 2026-10-23: kalp_r2_v2 (Kaplan-Meier win model + expiries; factor skew)

| Variant (60 sessions, paired vs v1) | none | tight | medium | mixed |
| --- | ---: | ---: | ---: | ---: |
| v2, kappa_factor 1.0 (default as written) | -32 | -23 | -35 | **-118** |
| v2, kappa_factor 3.0 | -105 | -112 | -170 | -239 |
| v2, kappa_factor 0 | +79 ± 17 | -20 ± 16 | -29 ± 18 | -2 ± 13 |
| v2, kappa_factor 0, kappa 0.4 | **+146 ± 32** | +20 ± 32 | +28 ± 41 | +3 ± 22 |
| v2, kappa_factor 0, kappa 0.4, min_edge 0.05 | +135 ± 35 | +47 ± 34 | +3 ± 42 | +13 ± 24 |

- The KM model fixes the underpricing (edge/unit 0.078 -> 0.149 with no rivals).
- **Factor skew is expensive:** every unit of skew shows up as negative edge vs fair (mixed field:
  -0.056/unit at kappa_factor 1). Unwinding by skew gives the customer our edge. An exchange hedge
  costs 0.01-0.03/unit. So, in this simulator, skew is a far dearer way to unwind than hedging.
  Lighter skew (kappa 0.4) is best on mean; variance stays high.

## 2026-10-23: toxicity layers (v2, kappa 0.4, kappa_factor 0, field medium, 60 sessions)

Layers on vs all off, paired:

| Customers | Off | On | Gain |
| --- | ---: | ---: | ---: |
| clean | 198 | 132 | -66 ± 39 |
| light | 98 | 202 | +104 ± 43 |
| heavy | -287 | 794 | +1,081 ± 69 |
| regime | 60 | 245 | +185 ± 54 |
| fast | 75 | 206 | +132 ± 49 |
| slow | 41 | 309 | +267 ± 49 |
| pool | -89 | 492 | +582 ± 54 |
| anon | -84 | 497 | +581 ± 54 |

Ablation (100 sessions, each layer alone vs none):

| Layer | clean | light | heavy |
| --- | ---: | ---: | ---: |
| flow alpha | -91 ± 28 | +66 ± 34 | +1,050 ± 58 |
| customer score | -61 ± 22 | +19 ± 22 | +367 ± 27 |
| VPIN widening | -10 ± 5 | -6 ± 7 | +6 ± 6 |

Flow alpha (regress the move after an interval on that interval's normalised customer imbalance) does
the work and even profits by leaning with informed flow. Both learned layers react to noise in clean
flow, because they act on any positive estimate.

## 2026-10-23: kalp_r2_v3 (significance gates: act at t > 2, or VPIN > 1.3x random level)

v3 vs v3 with all layers off, field medium, 100 sessions:

| clean | light | heavy | regime | fast | slow | pool | anon |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| +13 ± 11 | +14 ± 13 | +643 ± 44 | +51 ± 20 | +14 ± 16 | +23 ± 14 | +154 ± 22 | +112 ± 26 |

The clean-flow cost is gone, but the gate at t = 2 reacts too late (slow: +23 vs +267 ungated). Gate sweep below.

## 2026-10-23: gate sweep (v3 vs layers off, field medium, 100 sessions)

| Gate | clean | light | regime | slow | pool | heavy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| t 0.5 | -65 ± 24 | +58 | +103 | +165 | +438 | +1,010 |
| t 1.0 | -18 ± 16 | +45 | +51 | +101 | +330 | +945 |
| t 1.5 | -19 ± 12 | +29 | +39 | +44 | +249 | +799 |
| **t 1.0, VPIN gate 1.15 (new default)** | **-15 ± 18** | **+51** | **+80** | **+124** | **+353** | **+988** |
| t 2.0, VPIN gate 1.3 (first v3) | +13 ± 11 | +14 | +51 | +23 | +154 | +643 |

## 2026-10-23: confirmation on replay prices (r2_data.csv windows, 60 sessions, paired vs starter)

| Field | starter | v1 | v3 | v3 - starter |
| --- | ---: | ---: | ---: | ---: |
| medium | 118 | 70 | 201 | +83 ± 45 |
| mixed | 10 | -8 | 39 | +29 ± 28 |
| smart | 68 | 2 | 40 | -28 ± 23 |

## 2026-10-23: arena, field none, 40 sessions (v3 + 6 ported rivals, loss-leader excluded)

v3 31 ± 34, op_learner 24, op_gap_arb 13 (exchange only), op_mid_fixed 11, op_random_edge 9,
op_formula_tight -20, op_skew_mm -94. v3 has the top mean but is not significantly ahead; competing
learners compress everyone's edge (v3 edge/unit 0.036 here vs 0.08-0.15 against a scenario field).

## 2026-10-23: "not using inventory, too many losing sessions" (user) -> diagnosis and kalp_r2_v4

**Diagnosis (v3, 40 sessions):** edge is steady (medium 164, sd 16/session). All losses are inventory:
inventory PnL sd 301 (medium), 253 (tight); 15-19 of 40 sessions lose. The risk is *factor* exposure:
X_A = A + 2C + 2E, X_B = B + 2D + 2E. Product positions of +-30 add up to X_A ~ +-90.

**Floor:** all 50 RFQs match at once, so even a perfectly steered book lands ~+-50 units of factor
exposure away from target every interval (|change per match| 54 with no factor skew). Measured mean |X_A|
reaches ~50 with factor skew, which is that floor. Skew-only session sd is therefore ~250-300 at our
volume, whatever the parameters.

**v4 = v3 + product-skew dead zone (no skew below 50% of the effective limit) + Avellaneda-Stoikov factor
skew (gamma x exposure x factor variance to settlement) + batch-aware exposure (price against the exposure
expected after this match, 3 iterations) + optional quadratic fill penalty (off).**

Sweep, 100 sessions, clean customers (score = mean - 0.5 sd):

| Variant (medium field) | mean | sd | p5 | losing | util |
| --- | ---: | ---: | ---: | ---: | ---: |
| gamma 0 (dead zone only) | 205 | 389 | -315 | 28% | 0.81 |
| **gamma 5e-5, batch 3 (default)** | **212** | **292** | **-300** | **19%** | **0.82** |
| gamma 1e-4, batch 1 | 209 | 318 | -369 | 25% | 0.83 |
| gamma 4e-4 | 147-201 | 312-332 | | 27-36% | 0.83 |

Tight field: default 128 (sd 294, 34% losing) vs gamma 0 108 (sd 413, 42% losing).

**Optional factor hedge (`factor_hedge_band`, OFF by default per the no-hedging rule):** trade A / B
on the exchange to keep each factor within +-band. 100 sessions, synthetic:

| medium field | no hedge | band 80 | band 40 | band 15 | band 0 |
| --- | ---: | ---: | ---: | ---: | ---: |
| mean | 212 | 189 | 146 | 149 | 151 |
| sd | 292 | 256 | 178 | 123 | **112** |
| losing | 19% | 21% | 18% | 10% | **9%** |
| p5 | -300 | -319 | -200 | -22 | **-37** |
| edge | 163 | 163 | 161 | 160 | 160 |

The edge is unchanged; the mean gap is inventory luck on these paths (+49 vs -19; zero in expectation).
Band 0 costs ~14/session in fees (~1,450 A/B units at 0.01).

**Replay confirmation (100 sessions):**

| Field | v3 mean / sd / losing | v4 mean / sd / losing | v4 + hedge band 0 |
| --- | --- | --- | --- |
| medium | 180 / 312 / 30% | 155 / 263 / 30% | 129 / 122 / 13% |
| mixed | 54 / 201 / 40% | 38 / 160 / 40% | 23 / 56 / 33% |
| smart | 31 / 136 / 41% | 33 / 151 / 40% | 12 / 39 / 37% |
| tight | 130 / 291 / 31% | 104 / 238 / 38% | 57 / 106 / 31% |

Edge v3 = v4 in every field; means differ by inventory luck. Higher utilisation (0.71 -> 0.82) did NOT
raise units filled (2,049 vs 2,021): volume is limited by rivals and customers' hidden limits, not by
our inventory room.

**Toxic customers, paired v4 - v3, field medium, 100 sessions:** clean +24 ± 20, light +22 ± 22,
heavy -3 ± 19, regime +69 ± 24, slow +40 ± 23, pool +22 ± 20, anon +49 ± 22. Worst session better in all.

## 2026-10-23: first arena tournament, 35 bots (32 candidates + v4, v3, starter)

`round2/sim/arena.py`, heats of 8, 40 rounds per scenario, fields medium / mixed / tight x customers clean / heavy,
synthetic prices, seeds 101+ (1,200 heats, 15 min). Full table per bot: `round2/candidates/README.md`.
All 32 candidates: pre-flight passes, 0 stops, 0 penalties.

**Noise level:** `hyb_01/02/03` are unmodified copies of v4 (tuning agent died on a rate limit). On clean
customers v4 and its three copies scored 20 / 19 / 22 / 5, on heavy 90 / 73 / 96 / 63. Treat gaps under ~25 as noise.

**Rankings flip with the customer assumption.**
- Clean customers, top by mean: info_02_customer_bayes 58, info_04_slow_accum 49, info_01_vpin_buckets 40,
  hyb_07_exploiter 38, info_06_size_product 33, price_08_gapaware 29, hyb_05_pure_arb 29, v4 20.
- Heavy toxic customers, top: price_03_wintarget 319, price_06_volmax 236, price_08_gapaware 165, kalp_r2_v3 150,
  hyb_04_arb_mm 125, hyb_07_exploiter 117, v4 90. The "widening-only" info bots collapse there (info_01 -379,
  info_04 -394, info_02 -99): without the directional flow lean, informed customers pick us off (this is
  the same as v3 with its layers off, -287 in the earlier test). Their clean-flow lead (+20-40 over v4) is within ~2 se.
- Robust across both: price_08_gapaware (29 / 165, but sd ~290 / 255), hyb_07_exploiter (38 / 117, sd 125 / 157),
  kalp_r2_v3 (21 / 150), v4 (20 / 90). The heavy numbers are mostly *inventory* PnL from leaning with informed flow,
  which only exists if R2 customers really are informed that way.

**Tightest pricing loses again, now in a crowd.** price_06_volmax (every RFQ at the floor): 2,032 units, edge
-67/session on clean customers. risk_04_end_ramp and risk_05_variance_target also quote through fair (edge -117 / -111): broken as written, drop or fix.

**Gap arb is the steady earner.** hyb_05_pure_arb: 28.9/session, sd 9, 0% losing sessions, in every scenario (it needs
no customers). It is capacity-limited (limits), independent of rivals in this simulator (exchange trades fill at the mid, no
impact), and the same trade made 90% of everyone's Round 1 PnL. hyb_04_arb_mm (v4 + arb) scored only 13 on clean customers, below v4 alone (20), so the
combination loses to a capacity conflict: quoting and arb compete for the same limit room. A proper combination should be worth
roughly 20 + 29. This is the clearest improvement available and fits the "no hedging" rule: the arb is a separate profit source,
not inventory management (team decision, see CLAUDE.md).

**Hedgers:** risk_01_flat_hedger clean 15 mean / sd 28 / 32% losing (v4: 20 / 140 / 45%); heavy 13 (v4 90). Cuts variance as before, costs mean in heavy.

**Not finished (agents hit a rate limit 2026-10-23):** hyb_01-03 parameter tuning (copies of v4), README tables per family, pairwise tests vs v4 for each family.

## 2026-10-23: kalp_r2_v6 (v5 arb + lam_o per-order bonus + oversub 0.4) -> submission `round2/final_submission/3089_round2.py`
v6 = v5 (arb_frac 1.0, arb_gaps CD, thr 0.10) + per-order shadow value `lam_o` (from pts_f3_00_lambda) + `oversub` 0.4.
Points via `round2/sim/points.py`; `arbheavy` and `tightmm` populations added to points.py. Rounds are 20-50 sessions, noise ~ +-15.

| Screen (3x20, competitive) | points | elig |
| --- | ---: | ---: |
| v5 | 98.9 | 67% |
| v6 (lam_o 0.2, oversub 1) | 153.8 | 100% |

Finding that contradicts the brief: lam_o is not the main lever. v5/v6 at oversub 1.0 have a session PnL sd ~250-300, so 50-session
average PnL is <= 0 half the time in r1like/competitive (2x50: v6 points 91.5 / 71.9, elig 50%). Cutting the worst-case fill budget
(`oversub`) fixes the cliff (2x50, r1like / competitive points, elig 100% in all):

| oversub | r1like | competitive | arbheavy+tightmm+hogwar (2x40) |
| --- | ---: | ---: | --- |
| 1.0 | 91.5 | 71.9 | - |
| 0.5 | 153.2 | 155.7 | 144-164 |
| 0.3 | 167.9 | 163.8 | 146-167 |
| 0.4 (+lam_o 0.0 / 0.2 / 0.4, 2x40) | 172.8 / 178.9 / 181.0 | 150.0 / 151.6 / 162.9 | tightmm 133.1 / 137.1 / 143.1 |

Single-bot sweeps (40 sessions, tight / medium field): oversub 0.5 cuts session sd 214 -> 169 / 240 -> 182 for -27% / -12% mean.
Final defaults oversub 0.4, lam_o 0.4. Confirmation (3x30, seed0 7000): competitive 149.9, tightmm 146.5, arbheavy 159.7, r1like 160.4,
hogwar 177.6, all 100% eligible. Toxic heavy (competitive, 2x25): 183, replay prices tightmm 148.3. Weak spot: replay competitive 2x25
gave 71.9 with one ineligible round (avg PnL 9.6; 25-session rounds overstate the cliff but it is the residual risk). Pure arb: 68-92.
Demo session (run_demo, 20 intervals): +24.7, rank 1/3, 14 customer orders, 0 penalties, 0 rejected.

## 2026-10-23: kalp_r2_v7 = v6 without the VPIN / flow-alpha / per-customer layers (shelved: round2/shelved_vpin/)
Equivalence: v7 vs v6 with the layers switched off, 12 paired sessions, field medium: +0.00 +- 0.00. Points (3x30, seed0 7000, clean
customers): competitive 164.3, tightmm 132.5, arbheavy 152.0, r1like 169.3, hogwar 183.0, all 100% eligible (v6 with layers: 149.9 /
146.5 / 159.7 / 160.4 / 177.6; differences are within noise). Submission file is now v7. Toxic-flow insurance is gone: see shelved_vpin/README.md.

## 2026-10-23: harsh_r2_v1, branch r2_harsh

Standalone replacement built from the team's censored clearing-price ideas,
with a joint C/D/E portfolio optimizer, exact root neutrality, full interval
arbitrage capacity, tick-aware pricing, and exact whole-RFQ knapsack allocation.
No virtual arb ledger. Quote budgets account for both actual positions and
exchange targets because quote() precedes hedge(). Existing bots/submission preserved.

Tuning: 1,040 arena sessions across successive prototypes; independent 450-path
arb calibration. Selected fraction 1.0, cost multiplier 3.0, floor 0.0, per-order
bonus 0.1. Final strategy frozen before validation, LF source SHA256
503b0bcd2bc0fcebe168c0b51384b447f7b1a557e49550ecdb0651d40c69a859.

Final: 11 fields x 100-session rounds x two candidates = 2,200 sessions, seeds
65001-65100, with unseen rival population parameters. 24 teams (including v7 as
the 23rd rival), plus an explicit 23-team check. Won on points against v7 in
9 fields, tied R1-like, lost double-volatility/half-gap stress. Candidate:
zero stops, rejections, or penalties; positive average PnL in all 11 observed rounds.

| Field | Harsh points / PnL | v7 points / PnL |
| --- | ---: | ---: |
| competitive | 175.9 / 49.7 | 148.1 / 31.5 |
| tightmm | 176.0 / 50.3 | 131.3 / 28.9 |
| subsidized quote war | 154.5 / 62.9 | 100.1 / 36.6 |
| replay competitive | 183.7 / 57.5 | 157.4 / 12.0 |
| replay tightmm | 183.7 / 41.1 | 113.9 / 19.7 |
| vol x2, gaps x0.5 | 148.1 / 5.3 | 160.6 / 20.2 |

Paired PnL gain 95% CIs: competitive [+4.4,+31.9], tight [+7.8,+35.0].
Stress is a real weak spot: bootstrap eligibility only 67.7% versus v7 92.8%.
Replay prices overlap; confidence statements are conditional on the simulator.

100-session ablations (competitive): arb-only 91.8 points, PnL 56.7, zero RFQs;
no-arb 0 points, PnL -14.9, 80.8 RFQs/session. Full bot 175.9, PnL 49.7, 47.1 RFQs.
v6 cross-check (200 sessions): competitive 161.5 points / 26.7 PnL; heavy-toxic
183.7 / 273.2. New bot heavy-toxic 183.7 / 42.5: equal maximum points, less
directional information profit. No claim of dominance against unknown customer processes.

Six strategy invariant tests pass, including exhaustive small-book optimization
and the quote/rebalance race regression. Simulator and arena suites pass.
Twenty paired checks prove exact all-team trading outcomes with the optional
research quote acceleration. Actual WebSocket runner: 20 x 5-second intervals,
50 RFQs, seed 99123, replay row 800: PnL 170.7502, 439 customer RFQs, zero penalties,
rejections, or stops. Detailed methodology and reproducible final plans:
`explanations/harsh_r2_v1.md`, `reports/harsh_r2_v1_results.json`.

## 2026-10-24: kalp_harsh_r2_v1 (first written as harsh_r2_v2) = harsh_r2_v1 + four optional ideas (all off by default; defaults reproduce v1 exactly)

Paired runs in `round2/sim` (23 teams: candidate + a 22-rival population, same seeds per variant), 20-session
rounds. Seeds: 1001 (marginal/notional/taper), 2001 and 4001 (limit learner), 3001 and 5001 (guard, notional),
6001 (fresh-seed confirmation). dPnL is paired, per session, +- 1 se.

| Idea (flag) | Result | Verdict |
| --- | --- | --- |
| Marginal pricing: value a fill by its change in the hedged book (`marginal`) | competitive: orders 34 -> 13, PnL +2.5 +- 4.4, points 180 -> 175; tightmm: orders 104 -> 59, points 178 -> 174. order_bonus 0.2/0.3 does not win the orders back; `marg_h=3` is worse (orders 7) | rejected |
| Eligibility guard: estimate root vol / gap size online, scale bonuses to 0 and raise min_edge when it is high (`adaptive`) | never fires on replay, competitive, tightmm, arbheavy, r1like, hogwar (identical results). vol x2 / gaps x0.5: PnL 4.9 -> 15.6, sd 114 -> 69, P(100-session avg <= 0) 0.33 -> 0.01 (seeds 3001); 8.4 -> 12.3, sd 90 -> 73, 0.18 -> 0.05 (seeds 6001). vol x1.5 / gaps x0.7: 0.4 -> 6.3, P 0.48 -> 0.13 (5001); 17.3 -> 17.7 (6001). Costs volume/order points when the bot would have stayed eligible anyway (stress 6001: 148 -> 135) | adopt as insurance |
| Notional bonus (`notional_bonus` 0.05/0.1/0.2) | PnL -0.3 to -12.5 per session, always negative; points +1 to +8 in some fields (seeds 1001, 5001) but -8 on replay with fresh seeds (6001) | noise; keep 0 |
| Learn the customers' hidden limit (`learn_limit`, MAP uniform fit on RFQs we quoted; `explore` probes above the estimate) | limits never bind in competitive (a loss-leader fills every RFQ through mid): identical. sleepy, limits U(0.01,0.12): orders 357 -> 424, PnL +0.9 +- 4.8; default and wide limits: PnL -0.6/-0.9 (ns). explore 0.05 costs -1 to -5 | optional, low value |
| Taper the arb book to the settlement limits over the last interval (`taper=1`) | PnL -1.5 +- 0.8 (competitive), -3.8 +- 1.2 (tightmm), no points | rejected |

Points columns are noisy: 2-3 rounds per cell, and rank-1 vs rank-2 on PnL is 91.5 vs 83.4. The guard is judged on the
PnL mean/sd (eligibility probability), not on points. Candidate settings: `adaptive=True` (optionally `risk_lo=1.25,
risk_hi=2.0`, slightly better in mid stress: 20.7 vs 17.7 PnL, sd 50 vs 54); everything else at v1 defaults.

## 2026-10-24: Round 2 submission = harsh_r2_v1

Arena, 200 sessions per field, `synth:uncertain`, clean customers (v7 / harsh_r2_v1 / kalp_harsh_r2_v1 with defaults): mean PnL 48.8 / 67.8 / 69.4,
session sd 112 / 64 / 62, units filled 485 / 942 / 942; harsh_r2_v1 beat v7 in every field except that v7 had the lower mean in `r1` (35 vs 50).
`adaptive=True` vs harsh_r2_v1 on `synth:stress` (medium, mixed, tight): 63.1 vs 64.9 mean, head-to-head 47/53: no gain, so no options used.
Submission file: `round2/final_submission/3089_round2.py` (copy of `strategies/harsh_r2_v1.py`, docstring reworded, names removed).
Checks: `demo/run_demo.py --check-only` passes (its sample has only products A and B, so the bot declines all four sample orders there; it needs all
five prices, which the live R2 market has); full 20-interval, 50-RFQ WebSocket runner session passes (final PnL 170.75, 439 customer trades, no
penalties or rejects); the R2 simulator replay session gives 179.4 PnL, 464 customer trades, zero penalties.

## 2026-10-24: harsh_r2_v2, Hem comparison and economic capacity pricing

Refreshed `origin/hem` at `2a49258c2ebd384162922d5d18daa6e3ef580584` and copied
its `hem_r2_v1.py` unchanged into `round2/opponents/` for reproducible comparisons.
The published Hem result uses 10 RFQs and the demo/R1 engine and product specs;
we benchmark with 50 RFQs, 20 intervals, the R2 limits and fees, and real points.
Hem retains Harsh's optimizer/learner/knapsack and changes bonuses, hysteresis,
and product-inventory shading.

Research: 288 initial ablation sessions (seed 85001), 1,092 broad-screen sessions
(13 configurations, seed 86001), 1,920 fresh selection sessions (12 configurations,
seed 87001, rival population seed 17), and 1,200 independent 100-session Hem
ablation checks (seed 88001). All tried plans and results are retained in
`reports/harsh_r2_v2_tuning.json`, with explicit old defaults for reproducibility.

Hem's larger bonuses explain the extra RFQs: bonus-only gains +7.69/session in
competitive and +8.53 in tight. Shading alone reduces RFQs; lowering hysteresis
adds about 2.24/session in fees. Full Hem minus Harsh PnL is -5.87 in competitive
and +2.59 in tight, so broad PnL dominance was not established.

V2 adds actual-fee neutral continuation pricing for customer fills and soft
capacity charges beyond a reserved eight units. Knapsack budgets and exact
post-hedge factor neutrality remain. Selected defaults: hysteresis 3, order
bonus .6, notional bonus .03, skew .05, cost weight 1, reserve 8, capacity value
.04. The selected profile is on the three-objective selection Pareto frontier
and has highest selection mean points (177.91). Rejected alternatives include
blanket arb shrinkage (.85), larger reserves, higher hysteresis, removing skew,
cost pricing without enough flow incentive, and uncosted aggressive bonuses;
the saved screens expose their PnL/flow tradeoffs rather than hiding them.

Frozen before validation, strategy SHA256
`b62b593c6f84b7f4332041b8d654fe5c73132244dc822d36ac408ada40349fd8`.
Final: 14 fields x 100 shared sessions, fresh seeds 95001–95100, unseen rival
population seed 73, all three candidates plus 21 rivals (24 teams). Mean across
equally weighted fields: v2 PnL 49.44, RFQs 137.21, customer notional 80,940.34,
points 161.06; Hem 42.00 / 96.38 / 67,042.91 / 156.31; Harsh v1
41.46 / 80.84 / 53,826.26 / 143.09. V2 is the sole observed aggregate Pareto
frontier member among the three, not a proof of global or per-field optimality.
V2 vs Hem points: 11 wins, two ties, one loss. Vs Harsh v1: 12 wins, one tie,
one loss. Zero v2 penalties, rejects, or stops; max callback 168.25 ms.

Material limitation: vol x2 / gap x0.5 gives v2 -10.76 ± 11.02 PnL/session,
versus Hem +18.61 ± 10.19. Conditional bootstrap 100-session eligibility is
16.85% versus 96.10%. Observed eligibility is 13/14 fields. No universal claim.

Invariant tests, exhaustive capacity optimization, simulator/arena suites,
organizer preflight, and eight exact full/accelerated schedule checks pass.
Runtime Python 3.13.4 with Python 3.11 syntax validation. Full organizer runner
with R2 engine (20 x 5 s, 50 RFQs, seed 99023, replay row 800, both incumbents):
v2 +59.0954, 330 RFQs, 34.92 fees, zero penalties/rejections/stops. This one
operational session is not a performance benchmark. Details:
`explanations/harsh_r2_v2.md`, `reports/harsh_r2_v2_benchmark.md`, and
`reports/harsh_r2_v2_results.json`; raw artifacts `out/harsh_r2_v2/`.

## 2026-10-25: final R2 pick, all 13 of our bots in one 23-team arena

Every bot in `round2/strategies/` plus `kalp_harsh_r2_v1 adaptive=True`, with 10 rivals (every second bot of each
`points.py` population), in shared sessions. Synthetic base prices (200 sessions per field, seeds 400001+) and
`r2_data.csv` replay (100 sessions per field, seeds 410001+). Points from the PDF formula on bootstrapped 100-session
rounds. Scripts: `round2/analysis/r2_final_arena_all.py`, `r2_final_report.py`. Full write-up: `round2/reports/r2_final_pick.md`.

| Bot | Points synth | Points replay | Worst field | RFQs/session |
| --- | ---: | ---: | ---: | ---: |
| harsh_r2_v2 | 149.8 | 144.6 | 101.3 | 88 |
| hem_r2_v1 | 146.1 | 138.2 | 129.1 | 51 |
| kalp_harsh_r2_v1 | 127.6 | 133.4 | 120.9 | 36 |
| harsh_r2_v1 (submitted) | 124.0 | 133.4 | 117.6 | 36 |
| kalp_harsh adaptive | 125.5 | 124.3 | 108.6 | 36 |
| hem_r2_v2 | 112.1 | 102.7 | 86.2 | 11 |
| kalp_r2_v7 | 85.9 | 85.9 | 63.8 | 17 |

harsh_v2 beats hem_v1 by +20 to +34 in competitive, tightmm, sleepy and arbheavy, and loses by -30 (r1like) and -44
(hogwar), where rivals buy flow through the mid. Break-even P(loss-leader field) is about 41%. Decision: harsh_r2_v2.
hem_r2_v2 shows that PnL rank without flow is a bad trade: PnL rank 1-2, volume and orders ranks 9-13.
