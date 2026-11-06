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
