# Candidate bots

32 bots in four families, written by parallel agents, all passing the organisers' pre-flight with 0 stops and 0 penalties.
Ranked below by mean PnL on clean customers. Numbers are from one tournament (`round2/sim/arena.py`, heats of 8, 40 rounds x 3 rival fields (medium, mixed, tight) per customer type, synthetic prices, seeds 101+). Per-session means; `edge` is customer edge vs formula fair.

**Read with care:**
- Differences under ~25 are noise. `hyb_01/02/03` are *unmodified copies of v4* (their tuning agent hit a rate limit before applying parameters) and landed 5-22 apart on clean customers: that is the noise level.
- *Heavy* is a modelling assumption (30% of customers informed, 85% right, information about the next interval, readable from the interval's RFQ imbalance). Bots that lean on flow imbalance profit hugely from it in this simulator; we do not know that R2 customers are like that.
- No rival bot here is aware of the others: the field is a scenario generator plus the other candidates in the heat.

| Bot | Exchange trading | Idea | Clean: mean / sd / losing% | Clean edge | Heavy: mean / sd / losing% |
| --- | --- | --- | --- | ---: | --- |
| `info_02_customer_bayes` | no | per-customer markout, two-class Bayesian mixture, fade or decline flagged customers. | 58 / 190 / 37% | 26 | -99 / 221 / 66% |
| `info_04_slow_accum` | no | multi-interval accumulated imbalance for slow information (horizon 40 updates = 4 intervals). | 49 / 161 / 38% | 22 | -394 / 280 / 92% |
| `info_01_vpin_buckets` | no | volume-bucketed VPIN, widening only, no directional alpha. | 39 / 166 / 41% | 25 | -379 / 274 / 90% |
| `hyb_07_exploiter` | yes | decline flow that loss-leaders have bought, harvest the gap arb instead. | 38 / 125 / 35% | 12 | 117 / 157 / 21% |
| `info_06_size_product` | no | learn which product / size buckets carry the information and price those wider. | 33 / 175 / 42% | 24 | -49 / 135 / 57% |
| `price_08_gapaware` | no | spend the exchange gap. | 29 / 291 / 42% | 38 | 165 / 255 / 22% |
| `hyb_05_pure_arb` | yes | the Round 1 champion style: no customer quotes, only the exchange gap arb. | 29 / 9 / 0% | 0 | 29 / 9 / 0% |
| `price_01_undercut` | no | undercut the recent clearing level by one tick. | 27 / 165 / 43% | 16 | 93 / 176 / 28% |
| `price_02_sizeaware` | no | per-ORDER edge floors, size-scaled priors, per-unit budget ranking. | 26 / 153 / 41% | 17 | 85 / 151 / 30% |
| `hyb_02_minvar` | no | kalp_r2_v4 with tuned parameters (min-variance personality: parameters picked for the lowest sd / fewest losing sessions). | 22 / 138 / 42% | 16 | 96 / 182 / 34% |
| `info_03_fast_flow` | no | aggressive short-horizon flow follower (informed customers see the next ~2 updates). | 19 / 203 / 48% | 20 | -20 / 310 / 57% |
| `hyb_01_maxmean` | no | kalp_r2_v4 with tuned parameters (max-mean personality: parameters picked from the sweep for the highest mean PnL). | 19 / 144 / 42% | 14 | 73 / 167 / 36% |
| `price_04_quantile_cons` | no | conservative quantile pricer. | 18 / 144 / 48% | 7 | 9 / 114 / 50% |
| `risk_01_flat_hedger` | yes | HEDGES (exchange trades). | 15 / 28 / 32% | 16 | 13 / 30 / 38% |
| `risk_02_dynamic_band` | yes | HEDGES (exchange trades). | 14 / 77 / 47% | 20 | 42 / 78 / 29% |
| `hyb_04_arb_mm` | yes | kalp_r2_v4 quoting + exchange gap arbitrage in the spare limit capacity. | 13 / 146 / 48% | 13 | 125 / 169 / 21% |
| `price_05_quantile_aggr` | no | aggressive quantile pricer. | 11 / 245 / 49% | 14 | 13 / 230 / 55% |
| `hyb_09_specialist` | no | v4 that quotes only the formula products (C, D, E) and skips A and B. | 8 / 182 / 41% | 15 | 89 / 162 / 37% |
| `info_07_robust_const` | no | assume a fixed toxic share always, price the adverse selection into every quote, learn nothing. | 8 / 48 / 17% | 2 | -8 / 93 / 32% |
| `risk_06_netting_budget` | no | HEDGE-FREE (penalty guard only). | 7 / 101 / 50% | 11 | 63 / 127 / 30% |
| `info_05_regime` | no | HMM-lite + CUSUM toxic-regime detector, widening only inside a detected toxic regime. | 6 / 138 / 47% | 13 | -87 / 179 / 62% |
| `hyb_03_balanced` | no | kalp_r2_v4 with tuned parameters (balanced personality: parameters picked for mean - 0.5 sd). | 5 / 128 / 48% | 14 | 63 / 131 / 33% |
| `price_03_wintarget` | no | closed-loop control of the win rate per product. | 4 / 274 / 45% | 17 | 319 / 360 / 19% |
| `hyb_06_mirror` | no | v4 that refuses to chase a race to the bottom, or joins it only up to fair value. | 4 / 165 / 50% | 16 | 84 / 167 / 32% |
| `price_07_sniper` | no | quote only the best RFQs. | 3 / 152 / 48% | 10 | 64 / 134 / 34% |
| `hyb_08_ensemble` | no | three internal pricing arms, chosen by their recent realised edge per RFQ offered. | 2 / 163 / 47% | 17 | 111 / 188 / 30% |
| `risk_07_hard_wall` | no | HEDGE-FREE (penalty guard only). | -0 / 158 / 49% | 16 | 102 / 159 / 26% |
| `risk_03_gap_harvester` | no | HEDGE-FREE (penalty guard only). | -6 / 131 / 52% | 13 | 60 / 129 / 37% |
| `hyb_10_lowfee_hedger` | yes | v4 plus a light factor hedge, built to cost as little in fees as possible. | -7 / 125 / 47% | 19 | 85 / 146 / 31% |
| `price_06_volmax` | no | volume maximiser. | -67 / 273 / 57% | -67 | 236 / 346 / 26% |
| `risk_05_variance_target` | no | HEDGE-FREE (penalty guard only). | -113 / 423 / 57% | -111 | -115 / 408 / 61% |
| `risk_04_end_ramp` | no | HEDGE-FREE (penalty guard only). | -136 / 427 / 58% | -117 | -259 / 458 / 69% |

Reference rows from the same tournament (clean / heavy mean): kalp_r2_v4 20 / 90, kalp_r2_v3 21 / 150, organisers' starter 10 / -4.

Rerun: `python round2/sim/arena.py --dir round2/candidates round2/strategies/kalp_r2_v4.py round2/strategies/kalp_r2_v3.py round2/kit/r2_participant.py --mode heats --heat-size 8 --field medium,mixed,tight --toxic "clean;heavy" --sessions 40 --seed0 101 --dump out/arena_full.json` (about 15 minutes), or use the dashboard's Arena tab.
