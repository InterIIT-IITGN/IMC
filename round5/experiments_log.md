# Round 5 experiments log

Every idea tried, with numbers. Simulator: `round5/sim/` (README there). Paired seeds for every comparison. Tuning rows 0-1800 of the
R5 history (replay windows and the synthetic generator fitted on them); rows 1800-3000 are kept for confirmation.

## 2026-11-06: simulator validation

| Check | Result |
| --- | --- |
| Settlement and rule resolution vs the organisers' `settle_with` (all 300 products, random rand draws) | max relative error 4e-16 |
| Idle bot | PnL 0 |
| Full 6-interval session vs the organisers' `rfq/engine.py` (same window, RFQs, bot, rand draws; no hidden limits, no rivals) | PnL 4,056.6050 in both; 600 customer and 1,304 exchange trades in both; positions identical (`python round5/sim/test_engine.py`) |
| Synthetic prices vs history: resolved-gap sd by depth | ratio 0.97-1.07 at every depth 1-12 (R5), 0.92-1.02 (R4) |
| Speed | ~0.65 s per 100-interval session (10,000 RFQs, 1,004 price rows) single-threaded; 12 cores: ~4.5 sessions/s |
| Our bot on the organisers' R4 live paths (16 sessions, real RFQs, real winning prices) | arb PnL 145k/session; reference bang-bang 148k; our actual R4 formula arb was ~153k: **the sim reproduces our real R4 result** |

## 2026-11-06: the top-cluster arb gap (open)

The R4 top cluster (7669, 4389, 2152, 9786, 5624, and 5709) earned ~205-223k/session from exchange trading, against ~148k for the
best gap-sign bang-bang we can build. Their positions agree 96-99% with each other (same algorithm), 87% with ours. Measured on
the organisers' logs (`round5/analysis/r4_live/`, scratch scripts b1-b20):

- 7669 is at its limit 98.5% of the time; its sign agrees with −sign(resolved gap) only 72%.
- Its hold PnL (no fees) is 239k/session vs 164k for −sign(gap) (11 sessions), **uniformly across the 10 ticks of the interval**
  (+5k to +15k in every tick slot).
- Its excess comes from the shallow products (depth 0-3, i.e. base direction): base +20k, depth 1-3 +11k each, while the gap sign
  wins on depth 10-12. Base exchange PnL is positive in every session (10-25k) for all top teams.
- **Ruled out** (none predicts out of sample or reaches their PnL): gap thresholds / hysteresis (b = 0-2), EWMA or lagged gaps, a
  pooled or per-product linear predictor on 6 gap lags, cross-product ridge on all gaps, one-level noise, least-squares base implied
  by all products (any base weight), formula-implies-base lead-lag, per-session gap offsets, trend (10-200 tick lookbacks), reversion
  to the session start, net customer demand per base factor (all / by type), dealer exchange-flow impact, tick-of-interval
  structure, a data leak from the history (max increment correlation 0.10 at any offset = noise), a gradient-boosted classifier of
  7669's sign on 15 public price features (72.4% vs 71.2% for the gap sign).
- **Consequence for the simulator**: rivals' arb = `arb_mult` × R4 ratio × reference bang-bang, with `arb_mult` = 1.506 (R4 truth),
  and 1.0 / 1.25 as scenarios in which their edge does not carry over to R5.
- **Next**: (1) their decision timing (are they on later price versions than they appear?); (2) the R5 history for the same
  shallow-product excess; (3) ask other teams / organisers' forum for public strategy hints.

## 2026-11-06: Stage 1 (arb only, no RFQs), 2 sources × 12-16 sessions

R5 arb potential is ~615-630k/session (100 intervals), ~4x R4 (more products, deeper chains, larger gaps).

| a (x fee) | b (x gap sd) | hedge | rand_cap | PnL | sd | fees | exchange units |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.5 | 0 | ∞ | **630.9k** | 90.9k | 10.5k | 360k |
| 3 | 0.5 | 0 | ∞ | 627.2k | 91.5k | 8.3k | 269k |
| 1 | 0.5 | 0 | 300 | 626.3k | 83.2k | 10.5k | 360k |
| 1 | 0.5 | 1 | ∞ | 622.2k | 87.5k | 15.8k | 890k |
| 1 | 0.25 | 0 | ∞ | 609k | 91.6k | 16.1k | 548k |
| 0 | 0 | 0 | ∞ | 590.7k | 93.4k | 39.2k | 1.39M |
| 1 | 1.0 | 0 | ∞ | 557.4k | 75.1k | 5.4k | 186k |

- b = 0.5 is best at every a; a = 1-4 flat. **Chosen: a = 1, b = 0.5.**
- Base hedging (hedge_ratio 1) costs ~8k/session and cuts the sd by only ~4%: off (Sharpe ~7-8 already; eligibility is never at risk).
- Rand guard (flat products whose settlement sd x position > 300 at the close) costs ~4.5k for −8% sd: off by default, kept as a flag.

## 2026-11-06: Stage 2 (customer pricing), arb fixed at a = 1, b = 0.5; points at rival arb_mult 1.0 / 1.25 / 1.506

**Flat books** (`stage2a`, c_o per order on products <= 400, beta bps on products >= 5,000, budget = share of realised PnL):

| c_o | beta | budget | points (1.0 / 1.25 / 1.506) | PnL | orders | notional | subsidy |
| ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 0 | 0 | - | 917 / 579 / 300 | 627k | 0 | 0 | 0 |
| 30 | 20 | 0.05 | 1413 / 1133 / 805 | 593k | 829 | 7.5M | 34k |
| 30 | 20 | 0.15 | 1469 / 1156 / 994 | 533k | 1910 | 24.7M | 96k |
| 30 | 20 | 0.30 | 1465 / 1092 / 1024 | 473k | 2789 | 44.5M | 158k |

Flow is worth ~+500 points for the first ~35k/session of subsidy; returns fall fast after that. Flat books pay ~50 per order.

**Value-based bidding** (`stage2b`, new): per RFQ, choose the giveaway z maximising P(win | z) x (lam_o + lam_v x notional/1M − q x cost(z)),
with P(win | z) from the bot's own record of clearing prices of ALL RFQs in the same (log-price, size) bucket (last 60).

| lam_o | lam_v | budget | points (1.0 / 1.25 / 1.506) | mean | PnL | orders | notional | subsidy |
| ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 20 | 1000 | 0.10 | 1537 / 1259 / 964 | **1253** | 574k | 2322 | 5.5M | 43k |
| 20 | 2500 | 0.10 | 1489 / 1268 / 978 | 1245 | 552k | 1932 | 18.9M | 65k |
| 20 | 1000 | 0.05 | 1556 / 1234 / 906 | 1232 | 584k | 1789 | 4.3M | 33k |

Value bidding: ~19-24 per order (vs ~50 for flat books), orders rank 1. Chosen as the pricing engine.

## 2026-11-06: smart/dumb flow drift (the big one)

R5 history: an RFQ visible from the start of an interval predicts the move of its product by the end of the interval: smart +0.26
tick-sd (size 10: +0.50), dumb −0.20 (−0.32), normal +0.04; and again over the next interval (smart +0.23, dumb −0.27). The move is
in the base legs: the size-weighted smart-minus-dumb demand on each base factor (D = Σ type x side x qty x W[product]) predicts the
base move (tick-sd per sd of D): train +0.22 (same interval) / +0.25 (next interval); **holdout +0.24 / +0.30** (stable).
R4 history and R4 live: corr 0.01 (absent): this is new in R5 and does not explain the R4 top cluster.

Bot: expected per-tick base drift from D of this and the previous interval; formula products trade the gap net of the drift-implied
move over the gap's life (1 / (1 − phi)); base products hold ±limit in the drift direction when 10 ticks of drift > 2 fees.

| flow | replay train (24) | replay HOLDOUT rows 1800-3000 (20) | synth (16) | R4 live (13) |
| --- | ---: | ---: | ---: | ---: |
| off | 582k | 584k | 578k | 128.6k |
| fixed coefficient, flow_w 2 | 1,479k | **1,350k** | **215k** | 88k |
| online-learnt (k0 = 100), flow_w 1 | 1,479k | - | 523k | 128.4k |

The fixed coefficient is a disaster where the structure differs (the synthetic customers look ahead on their own product, not the base
legs). **Learning the coefficient online** (regression of each interval's base move on D_cur, D_prev; prior = the history fit with
k0 pseudo-observations, floored at 0) keeps the whole gain where the signal exists and costs ~0-9% where it does not.
**Chosen: flow_w = 1, flow_k0 = 100, base positions on.**

## 2026-11-06: Stage 2 again with flow on (prices of flow re-tuned; PnL is ~2.4x larger so the budget scales)

`stage2c` / `stage2d` (replay train + synth, 12 sessions each; points worst over rival arb_mult 1.0 / 1.25 / 1.506):

| lam_o | lam_v | budget | worst | replay @1.506 | synth @1.506 | orders | notional | subsidy |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 25 | 2500 | 0.10 | 1425 | 1917 | 934 | 2821 | 26.6M | 105k |
| 25 | 5000 | 0.25 | 1463 | 2000 | 925 | 3420 | 61.5M | 261k |
| 25 | 1000 | 0.10 | 1354 | 1841 | 866 | 2829 | 7.3M | 63k |

`stage2e` customer types (smart_ticks, dumb/smart multipliers, decline smart size 10): all within ±1%; smart_ticks = 2 kept.
`stage2f` pacing (back-loaded / front-loaded) and the live rank controller: both worse (−20 to −150 points); off.

## 2026-11-06: Stage 3 robustness (HOLDOUT rows 1800-3000 + synth; rival subsidies x 0.6 / 1 / 1.5; rival arb x 1.0 / 1.506 / 2.4)

Worst over rival arb strength (2.4 = rivals also find the flow edge):

| lam_v | budget | replay fs 0.6 / 1 / 1.5 | synth fs 0.6 / 1 / 1.5 | mean of all 18 cells | min |
| ---: | ---: | --- | --- | ---: | ---: |
| 2500 | 0.15 | 1425 / 1401 / 1454 | 895 / 858 / 858 | **1403** | 858 |
| 2500 | 0.10 | 1463 / 1424 / 1454 | 858 / 858 / 816 | 1394 | 816 |
| 2500 | 0.25 | 1371 / 1401 / 1454 | 934 / 895 / 858 | 1386 | 858 |
| 5000 | 0.25 | 1189 / 1229 / 1319 | 934 / 895 / 895 | 1371 | 895 |

**Final: a = 1, b = 0.5, flow (w 1, k0 100, base on), value bids lam_o 25 / lam_v 2500, budget 0.15, smart_ticks 2.**

Final checks (`round5/final_submission/3089_round5.py`, holdout replay, 12 sessions): PnL 1.17M (sd 0.10M), 4,016 orders, 42.3M notional,
points 1,917 at rival arb 1.506 (ranks 1 / 3 / 1); quoting every tick gives identical results to quoting on the interval's first and last
row; exchange fills delayed one row with prob 0.3: PnL −4%; max call 40 ms; 0 errors, 0 penalties, 0 rejects. Organisers'
`r5_demo.py --check-only` passed; an 8-interval live demo through the organisers' runner: no SLOW warnings, 0 rejects, 0 penalties,
PnL +76.6k (rank 1 of 3).

## 2026-11-06: team bots found on other branches, and a field of R4 team models

Bots: `bhavay_r5_v1` (origin/bhavay_r5; also his `final_submission/3089_round5.py`, identical), `raj_r5_v1`, `raj_r5_v2` (origin/raj_r5),
copied to `round5/arena/bots/`. **raj_r5_v2 has a bug**: `_formula_fair` omits `MODEL["constants"]`, so formula fairs are off by the rule
constant (P165: 105.9k vs exchange 130.4k) and it sells giants ~20% under the price: −19M/session. A patched copy (`raj_r5_v2_fixed`, constant
added at both call sites) quotes and trades almost nothing (−0.5k/session, 1 fill): v2 needs more than that fix.

**New rival field `BotField` (`fit_rivals.py`, `rivals_r4.json`)**: every R4 team as a quoting model fitted by maximum likelihood on all 105k
R4 RFQs (winner's giveaway beats every other team's): P(quote through the price) logistic, giveaway lognormal, both in log price, log size
and session phase; constant bps above R4's price range. Replaying the R4 RFQs through it (`validate_rivals.py`): per-team fills / notional /
giveaway correlate 0.997 / 0.991 / 0.998 with the real ones, cost per order matches (5709 69.8 vs 68.9, 2792 19.3 vs 18.5, 2259 92.7 vs
96.6), and each team's price-bin mix is reproduced (2259: 56% / 57% in the top bin; 2792: 2% / 2%).

Arena (all bots in the same sessions; holdout replay rows 1800-3000 and synth, 24 sessions each; points at rival arb 1.0 / 1.506 / 2.4):

| Field | Bot | replay points | synth points | replay PnL | orders | notional |
| --- | --- | --- | --- | ---: | ---: | ---: |
| statistical (old) | kalp_r5_final | 1806 / 1806 / 1353 | 1386 / 927 / 853 | 1.26M | 1621 | 13.0M |
| | bhavay_r5_v1 | 1371 / 974 / 947 | 1170 / 913 / 905 | 490k | 1275 | 33.2M |
| | raj_r5_v1 | 864 / 834 / 834 | 883 / 853 / 853 | 289k | 1391 | 18.7M |
| | raj_r5_v2 | 0 (−19M) | 0 (−20M) | | | |
| **R4 team models (new)** | kalp_r5_final | **1957 / 1957 / 1504** | **1467 / 1008 / 902** | 1.17M | 2758 | 47.3M |
| | bhavay_r5_v1 | 1421 / 967 / 905 | 1268 / 966 / 928 | 493k | 2520 | 33.5M |
| | raj_r5_v1 | 863 / 812 / 802 | 942 / 891 / 882 | 287k | 1223 | 30.1M |

Re-tune against the team-model field (`stage4_botfield.csv`, train replay + synth): lam_o 15 / lam_v 2500 / budget 0.15 is best (mean 1464, min
930 vs 1443 / 888 for lam_o 25). **Submission updated to lam_o = 15.** Bhavay's bot is close to ours only where the flow edge is absent (synth).

## 2026-11-06: synthetic sessions with history-like customer flow (`synthflow`)

`market.FlowSynth` (fit: `market.fit_flow`, train rows 0-1800; check: `python round5/sim/validate_flow.py`). RFQs are drawn as in the
history (12 ids, uniform products, sizes 2/4/10, sides 50/50); their impact moves the base prices, and the formula products follow through
their rules. Impact = 0.77 x per-RFQ impact (each RFQ moves its own product by m(type, size, window) x its tick sd, carried by its base legs)
+ 0.54 x factor impact (type demand on each base factor, beta(type, window)): neither part alone reproduces both statistics of the history.

| Statistic (train history vs synthflow, 8 sessions) | history | synthetic |
| --- | ---: | ---: |
| smart RFQ, own product, rows 0-9 (tick sd), all sizes / size 10 | +0.249 / +0.477 | +0.250 / +0.434 |
| dumb RFQ, rows 0-9 | −0.173 / −0.381 | −0.200 / −0.353 |
| smart RFQ, next interval | +0.228 / +0.409 | +0.190 / +0.376 |
| dumb RFQ, next interval | −0.256 / −0.466 | −0.252 / −0.461 |
| factor beta smart (same interval / match / next) | 0.179 / 0.035 / 0.180 | 0.180 / 0.029 / 0.147 |
| factor beta dumb | −0.135 / −0.024 / −0.180 | −0.122 / −0.026 / −0.166 |
| base tick sd ratio; formula gap sd ratio | 1 | 0.999; 0.984 |

Arena on synthflow (24 sessions, R4 team-model field, rival arb x1.506): kalp_r5_final **1,874** (PnL 1.02M, ranks 1/2/3), bhavay_r5_v1 946,
raj_r5_v1 891. Full table: `round5/arena/results/scoring_synthflow_arb*.csv`.

## 2026-11-06 evening: phase 2 (PLAN_PHASE2.md), W1-W8

- **W1 online customer types** (`type_learn`, 20-tick markout per id shrunk to the EDA prior with weight `type_k`): synthflow normal types: v1
  1.006M vs 954k (k 200), same points (PnL rank 1 both); **types shuffled (perm 3): v1 482k / 1,490 pts vs 733k / 1,954 pts (k 200)**; UD5M also
  smart: equal. Adopted, k = 200.
- **W2 full-length real-time demo** (100 intervals, organisers' runner, v1, CPU shared with arena runs): no SLOW warnings, no rejects, no
  penalties through interval 90+ (`round5/results/realtime/v1_100int.log`).
- **W3 smooth clearing model** (online RLS of log winning giveaway on log price, log price^2, log size, phase): mean points over replay / synthflow /
  synth x 3 rival-arb levels 1,537 vs 1,522 (bucket CDF); gain only where the flow edge is absent. Adopted (`clear_model` smooth).
- **W4 per-interval allocator** (fund best EV per subsidy first, cap = share of budget room): +50k PnL but fewer orders: 1,491-1,506 points vs
  1,537. Not adopted.
- **W7 dumb-flow pricing** (`dumb_ticks` 0.5 / 1): no gain. **smart_ticks 0** (no charge on smart RFQs): volume rank 2 -> 1 on replay and synthflow
  (2,000 points at rival arb 1.0 / 1.506), +47 at 2.4 on synthflow, −10 on replay at 2.4. Adopted.
- **W8 ablation** (replay / synthflow / synth, points at rival arb 1.506): flow drift off 1,099 / 1,099 / 1,099 vs 1,954 / 1,954 / 1,035; flow base book
  off 1,954 / 1,772 / 1,035; flat books instead of value bids 1,954 / 1,861 / 858; rand guard off: equal. Every module earns its place.
- **W5 (rival-specific live models) and W6 (rank-aware values)**: not done; the naive rank controller lost points earlier and the research below
  (sacrifice analysis) answers the same question at the strategy level.
- Candidate **kalp_r5_v2** = v1 + type_learn + smooth clearing + smart_ticks 0 (`round5/strategies/kalp_r5_v2.py`; pre-flight passed).

## 2026-11-06 evening: points-maximisation research (`round5/STRATEGY_RESEARCH.md`)

R4 table: balanced teams mean 1,099 (best 1,362), arb-only 574 (1,289), flow-heavy 724 (1,036). Frontier on synthflow x rival arb 1.0-3.2 x rival
flow aggression x1/x2: sacrificing PnL = ~1,000-point floor; specialising in one flow ranking never wins; robust optimum budget 30%, lam_o 30,
lam_v 3,750 (v3): 24-cell confirmation mean 1,330 / worst 963 vs v2 1,260 / 603. Live rank controller: 1,265-1,279, not adopted.
**Submission = kalp_r5_v3** (`round5/final_submission/3089_round5.py`; pre-flight passed; 10-interval real-time demo clean). v1 full 100-interval
real-time demo: PnL +1.06M, 0 penalties, 0 rejects, no SLOW.

## 2026-11-06 evening: the R4 top cluster's extra edge, found (largely): slowly decaying informed-flow signal

Bhavay's construction confirmed on R4 live (`round5/analysis/r4_live/decayed_flow.py`, 13 sessions): F = exponentially decayed smart − dumb demand
on each base factor (R4 given types). corr(F, next-10-tick base move): half-life 1 interval +0.019 (t 3.6), 4: +0.041 (t 8.0), **8-16: +0.049 (t 9.5)**;
**corr(F, 7669's total base exposure) +0.30 / +0.48 / +0.54 / +0.54**. My earlier R4 test (per-interval demand, corr 0.014) missed it because the
R4 impact is small per interval but persistent, so the accumulated flow carries the signal. The top cluster traded informed flow in R4.
R5 history: no slow component beyond the 2 intervals the bot already uses (corr of flow older than 2 intervals with the next move, given the current
and previous interval's demand: |t| <= 1.2 at every half-life 1-32, train and holdout): R5's impact is faster and larger, and v1-v3 already capture it.
Implication: the R4 leaders already trade informed flow, so expect them to exploit R5's too. This supports the robust budget of v3 (rival arb 2.4-3.2x cells).

## 2026-11-06 evening: arena with Harsh's R5 bots (main, PR #23), live spec 150 RFQs/interval

Harsh's README gives the organisers' live spec: 100 intervals, **150 RFQs per interval**, 1,000 sessions. Synthetic sessions now use `synthflow`
(history-like customers and price impact) with `"rfqs": 150`; the history replay keeps its real 100 RFQs/interval. Field: R4 team models.

Arena (6 team bots in the same sessions; `round5/arena/results6/`), points at rival arb 1.0 / 1.506 / 2.4:

| Bot | holdout replay | synthflow 150 RFQs | PnL replay / synthflow |
| --- | --- | --- | --- |
| harsh_r5_v2 | 1957 / 1957 / 1957 | 1832 / 1832 / 1371 | 1.56M / 978k |
| harsh_strategy_r5_v2 | 1872 / 1872 / 1872 | 1752 / 1752 / 1253 | 1.55M / 923k |
| kalp_r5_v3 | 1479 / 1479 / 997 | 1669 / 1669 / 1196 | 1.09M / 928k |
| kalp_r5_v1 | 1179 / 1179 / 770 | 1413 / 1413 / 1025 | 1.31M / 1.20M |
| bhavay_r5_v1 | 1140 / 825 / 802 | 922 / 680 / 657 | 491k / 385k |
| raj_r5_v1 | 727 / 721 / 721 | 695 / 649 / 649 | 287k / 303k |

Each bot ALONE vs the field (what a submission faces), points at rival arb 1.0 / 1.506 / 2.4 / 3.2:

| Bot | holdout replay | synthflow 150 RFQs |
| --- | --- | --- |
| harsh_r5_v2 | **2000 / 2000 / 2000 / 1510** (PnL 1.62M) | 1977 / 1977 / **1489** / 1124 (1.14M) |
| harsh_strategy_r5_v2 | **2000 / 2000 / 2000 / 1510** (1.60M) | **2000 / 2000** / 1482 / **1147** (1.09M) |
| kalp_r5_v1 | 1954 / 1954 / 1464 / 1082 (1.16M) | 1954 / 1954 / 1407 / 1086 (1.09M) |
| kalp_r5_v3 | 2000 / 1580 / 1111 / 1020 (842k) | 1977 / 1767 / 1181 / 1028 (833k) |
| bhavay_r5_v1 | 1512 / 1096 / 952 / 952 | 1374 / 954 / 863 / 852 |
| raj_r5_v1 | 930 / 839 / 828 / 821 | 945 / 813 / 786 / 782 |

Harsh's impact model (per base leg: g(size) x leg tick sd x sign(weight), linear build-up over ~20-30 ticks, plus a learnt slow kernel) earns ~40%
more PnL than ours on the real history; v3's 30% flow budget overspends at 150 RFQs/interval (giveaway 360k/session). **Recommendation: submit
Harsh's bot (harsh_r5_v2 or strategy_r5_v2: equal on replay, strategy_r5_v2 slightly better on synthflow at parity and at 3.2x).** Its largest
callback in the parallel sim was 480-680 ms (ours 170-240 ms): real-time check below.

## 2026-11-06 evening: retune Kalp's bot at the live spec (100 intervals, 150 RFQs/interval)

Only Kalp's bot was retuned (Harsh's bots were already tuned to the spec by Harsh; Bhavay's and Raj's are evaluated as committed). Grid
(`round5/results/tune150/kalp.csv`): lam_o {15, 30, 60} x lam_v {1500, 3750} x budget {0.1, 0.2, 0.3}; replay TRAIN rows 0-1800 + synthflow at 150
RFQs, tuning seeds 101+; mean points over rival arb 1.0 / 1.506 / 2.4 / 3.2. Best: budget **0.2** (0.3 overspends at 150 RFQs: giveaway ~365k);
lam_o 15 / lam_v 3750: 1,608; **lam_o 30 / lam_v 1500: 1,605, chosen** (higher PnL 1.03M vs 0.99M, better at 2.4x: 1,431 vs 1,391, 2x the orders);
v3 setting (30 / 3750 / 0.3): 1,549. **kalp_r5_v4** = v3 with lam_o 30, lam_v 1500, budget 0.2 (`round5/strategies/kalp_r5_v4.py`, pre-flight passed).

## 2026-11-06 night: proper fine-tune of Kalp's bot at the live spec (coarse -> fine)

Data: replay TRAIN rows 0-1800 + synthflow at 150 RFQs/interval (tuning seeds 301+ / 401+, disjoint from the evaluation seeds); field = R4 team
models; objective = mean points over rival arb 1.0 / 1.506 / 2.4 / 3.2 and both sources.
- **Coarse** (`round5/results/finetune/coarse.csv`): 80 random settings over a, b, flow_w, flow_k0, type_k, lam_o, lam_v, budget, smart_ticks,
  clear_model; 10 sessions per source (502 s). Marginals: type_k 500 > 100-200 (+90); lam_v 2500 > 1500 > 750; lam_o 20-30 > 10; budget 0.15-0.25 >
  0.1; smart_ticks 1 > 0 (+45); flow_k0 100 best; a, b, flow_w flat. Best 1,669.
- **Fine** (`fine.csv`): 50 random settings around it (type_k 500-2000, lam_v 2000-3500, lam_o 15-30, budget 0.15-0.25, flow_w 1.0/1.3, clear model),
  12 sessions per source (399 s). Plateau at **1,686**; lam_o 15 > 20 > 30; smooth > bucket (+16); the rest flat.
- **kalp_r5_v5** = a 1, b 0.5, flow_w 1.0, flow_k0 100, type_k 1000, lam_o 15, lam_v 2500, budget 0.15, smart_ticks 1, smooth (the tied-best setting
  with the highest PnL, 1.18M). v4 region: ~1,605. Pre-flight passed.
- Pulled from GitHub (main / hem / r5_combined): Hem's hem_v1 (Harsh's R4 engine ported), hem_v2, hem_v3; Harsh, Bhavay and Raj bots unchanged
  since the last arena. r5_harsh's final_submission is an older Kalp build (v1 settings), not a separate bot.

## 2026-11-06 night: final comparison of every team candidate (solo vs field, live spec, eval seeds 11+; `round5/arena/results8/solo.json`)

Mean points over rival arb 1.0 / 1.506 / 2.4 / 3.2: history holdout | synthflow 150 RFQs | both:
harsh_r5_v2 1878 | 1579 | **1729**; harsh_strategy_r5_v2 1878 | 1579 | **1729**; hem_v3 1878 | 1579 | **1729**; kalp_r5_v5 1655 | 1597 | 1626;
kalp_r5_v1 1617 | 1600 | 1609; hem_v2 1601 | 1579 | 1590; kalp_r5_v4 1552 | 1563 | 1558; hem_v1 1265 | 1161 | 1213; bhavay_r5_v1 1128 | 1056 | 1092;
raj_r5_v1 854 | 826 | 840. 0 errors, 0 penalties; largest callback 164-520 ms. Decision left to the team (Kalp).

## 2026-11-06 night: larger test (`round5/arena/results9/`)

Solo (each bot alone vs the R4 team-model field; 3 x 16 sessions per source, live spec): mean points over rival arb 1.0-3.2, holdout | synthflow | both:
harsh_r5_v2 1878 | 1636 | **1757**; harsh_strategy_r5_v2 1878 | 1622 | 1750; hem_v3 1878 | 1618 | 1748; kalp_r5_v1 1609 | 1610 | 1609; kalp_r5_v5
1608 | 1605 | 1606; hem_v2 1592 | 1585 | 1589; kalp_r5_v4 1533 | 1557 | 1545; hem_v1 1245 | 1196 | 1221; bhavay 1145 | 1020 | 1082; raj 854 | 837 | 846.
Arena (all 10 bots in the same sessions, 2 x 12 per source), points at rival arb 1.506, holdout | synthflow: **harsh_strategy_r5_v2 1853 | 1591**,
hem_v3 1810 | 1483, harsh_r5_v2 1620 | 1531 (its shadow prices back off and B / hem_v3 take the notional: volume 242 / 273 points), hem_v2 978 | 1104,
kalp v5 / v4 / v1 899 / 828 / 810 | 1282 / 1084 / 1159 (outbid on almost every RFQ), hem_v1 788 | 986, bhavay 802 | 672, raj 649 | 653.
Conclusion: A leads by 7 points alone; B leads by 60-230 points when rivals also buy flow aggressively. With the customers guaranteed to be the
demo's, the gate of hem_v3 is unnecessary. **Recommendation: harsh_strategy_r5_v2.**

## 2026-11-06 ~22:00 IST: FINAL SUBMISSION = harsh_strategy_r5_v2

`round5/final_submission/3089_round5.py` = `round5/strategies/strategy_r5_v2.py` (Harsh, byte-identical). Real-time 30-interval demo through the
organisers' runner: no SLOW warnings, 0 rejects, 0 penalties, PnL +249k (rank 1 of 3); pre-flight passed; parses as Python 3.11; imports math, re,
numpy only. The previous submission (kalp_r5_v3) is kept in `round5/final_submission/candidates/`.
- Final file's header rewritten for an outside reader (no team-member names, no internal paths); code verified identical (AST, docstrings
  excluded) to strategy_r5_v2; pre-flight passed again.
