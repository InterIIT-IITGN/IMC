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
