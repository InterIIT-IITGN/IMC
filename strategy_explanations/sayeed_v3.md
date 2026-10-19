# sayeed_v3 (later-round dealer)

**v3 = v2 + three parts that make it work beyond the 2-product demo.** On demo-like products it reduces to v2 (checked).
The simulator results that drove this are in `sim/README.md`. v1 and v2 evidence are in `RESULTS.md` and
`strategy_explanations/sayeed_r1_v2.md`.

## Why

On the simulated later tiers, v2 had three failures:

1. **Fixed price units.** Its pair-trading thresholds were 0.07 / 0.15 price units, tuned to a 100-priced product. On a 2,000-priced product
   with impact, its own trades flipped the gap every update: 10,417 trades in 3 intervals and **−3.9 million per session**.
2. **No cost model.** Its exit values assumed execution at the mid. With a bid–ask spread and impact, it quoted negative effective markups.
3. **One unit for every product.** Markups, priors, hedge bands and risk buffers were in absolute units, which mean nothing across prices from 5 to 800.

## What changed

| Part | What it does | Switch |
|---|---|---|
| **Execution-cost model** | Per-unit cost = fee + multiplier · (half-spread + ½ · impact · size). It reads `market["book"]` when the exchange publishes one, and otherwise learns from our own fills (slippage vs the pre-trade price, regressed on size). With no book and no slippage (the demo) the cost is exactly the fee. | `use_costs` |
| — used in quoting | Exit values (unwinding in the product itself, or routing the hedge) include spread and impact at the order's size | |
| — used in pair trading | Trade size is capped where the marginal gain turns negative, Δ ≤ (\|gap\| − fixed cost) / impact slope, counting both legs. This removes trading against its own impact | |
| — used in hedging | Per-update hedge slices are capped so each moves the price by at most 0.5σ (doubled in the final window). The cheapest route accounts for size | |
| — used in pre-hedging | Each pre-hedge shrinks by extra cost / (2γσ²), so it only pre-hedges what's worth its spread and impact | |
| **Scale-free units** | Each product's own per-update volatility is tracked | `use_scale` (parts: `scale_parts`) |
| — `units` | When product volatilities differ by more than 3× (anything beyond the demo), the auction learner's markups, prior and profit floor are measured in that product's volatility units | |
| — `arb` | Pair-trading thresholds are in units of the product's gap size: entry 0.7×, full 1.5×, final window 0.95 / 0.85 / 0.75 / 0.4×. They use a per-product prior (`gap_rms_prior`, estimate offline from the release; default 0.0005 × value), updated slowly (window about 500 updates) | |
| — `band` | Hedge bands are in risk units (0.64 PnL per update; that's 2 units of A on the demo) | |
| — `span` | The quote grid reaches 3σ | |
| — `risk` | The drawdown stop and subsidy buffer scale with R = √Σ(limit·σ·multiplier)². On the demo R = 22.6, which gives v2's 60 / 2.0 exactly | |
| — `budget` | The match-variance budget scales with a running average of order notional, relative to the demo's 800 | |
| **Informed-flow defence** | Markouts 10 updates after each fill, by customer id (shrunk mean, dead zone 0.8σ, ≥ 6 fills), by size relative to the limit, and overall (strict t-test). It widens quotes where flow is reliably toxic. **Off by default**: the simulator says it costs more good flow than it saves (below) | `use_toxicity` |

## Evidence

**Real demo files (regression)**, 36 sessions per cell. "Worst case" is the bootstrapped 5th percentile of a 10-session round average.

| Field / data | v2 PnL / fills / worst case | v3 PnL / fills / worst case |
|---|---|---|
| demo / train | 11.40 / 35.1 / 9.84 | 11.51 / 34.7 / 9.59 |
| demo / holdout | 6.88 / 33.6 / 4.78 | 7.15 / 33.3 / 4.32 |
| tight / train | 10.53 / 29.7 / 7.19 | 10.78 / 29.7 / 7.38 |
| tight / holdout | 6.94 / 28.5 / 4.64 | 7.19 / 29.0 / 4.24 |
| champion / train | 11.39 / 26.6 / 8.13 | 11.40 / 26.1 / 7.76 |
| champion / holdout | 7.25 / 24.5 / 4.54 | 6.90 / 24.1 / 3.88 |
| 100 RFQs, demo / holdout | 94.7 / 449 | 92.8 / 446 |
| 100 RFQs, tight / holdout | 27.0 / 343 | 29.5 / 347 |

- Mean PnL is 9.15 vs 9.06. Fills are equal within noise. The worst case is slightly lower (about −0.4), from the volatility-adaptive hedge band.
- **Official 5-second session** (seed 42): **+7.57** (v2 +6.45), 34 orders, rank 1, 0 rejections, 0 late messages.

**Simulated tiers** (`eval/v3_ablation.py`, world seed 1; 8 / 6 / 4 sessions; difficult tier at 6 intervals). "Best rival fills" is per session.

| Tier | Config | Mean PnL | % positive | Worst case | Fills | Notional | Spread + impact cost | Informed markout PnL | Best rival fills |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| beginner | v2 | 162.5 | 100 | 136.2 | 234 | 196,474 | 0 | — | 28 |
| beginner | **v3** | **172.5** | 100 | **150.7** | **265** | **246,909** | 0 | — | 19 |
| moderate | v2 | 683.7 | 100 | 470.9 | 225 | 391,542 | 694 | −267 | 406 |
| moderate | v3 (toxicity on) | 878.1 | 100 | 716.8 | 570 | 1,177,305 | 483 | −616 | 236 |
| moderate | **v3 (default, toxicity off)** | **954.4** | 100 | **773.7** | **660** | **1,360,571** | 522 | −899 | 179 |
| moderate | v3, costs off | 843.4 | 100 | 658.3 | 612 | 1,255,894 | 709 | −744 | 215 |
| moderate | v3, scale off | 822.3 | 100 | 598.8 | 176 | 302,436 | 482 | −170 | 433 |
| difficult | v2 (20 intervals) | −3,870,402 | 0 | — | 22 | 38,992 | 6,884,137 | −44 | 727 |
| difficult | **v3** | **+244.2** | 75 | **+111.4** | 20 | 18,411 | 600 | −22 | 252 |
| difficult | v3, costs off | −1,025,368 | 0 | −1,156,123 | 15 | 24,693 | 1,846,609 | −6 | 220 |
| difficult | v3, scale off | +105.0 | 50 | −18.4 | 9.5 | 10,416 | 572 | −8 | 257 |

**What each part buys:**
- **Cost model.** It's what makes the impact tiers survivable (−1.0 million → +244), and it saves 226 of spread/impact cost on moderate.
- **Scale-free units.** They drive the volume: 3.2× the fills on moderate and 2× on difficult, plus higher PnL and worst case on every tier.
- **Informed-flow defence, as built, is net negative.** It does cut informed losses (−899 → −616), but it turns away more liquidity flow than that's worth (PnL 954 → 878).
  - In-session learning is data-starved: bot state resets every session, so each informed customer is seen about 11 times.
  - Better lever: the organisers send each team **its own trades for every session** after a round. If customer ids persist, toxic ids can be found offline and hard-coded. That's the plan for Round 3+.

## Known weaknesses (next work)

- **Difficult-tier volume is low.** v3 wins 20 fills per session vs the best rival's 252.
  - It is profitable while the rivals lose (−465 on average). If they lose on average across the round, the gate makes them ineligible, so our volume rank could still score.
  - But the cause is real: when hedging costs more than the customer edge, v3 declines the order. The fix is "warehousing" inventory: hold the position and let offsetting customer flow net it, instead of paying to hedge.
- **Speed.** Quote time at 1,000 products × 100 RFQs is p99 249 ms (v2: 146 ms). That's under the 1 s limit, but near the bot's own 0.3 s budget (beyond it, the remaining orders keep their previous quotes). Optimising the batch bisection is next.
- **Untested inputs.** Estimated relationships (cointegration, lead–lag fair values) are not used yet; `gap_rms_prior` and future relationship parameters should come from each round's release (`sim/calibrate.py`, `analysis/`).
- **Simulated evidence only.** All the simulator numbers come from our own guesses of the later rounds. They show mechanisms, not real-round expectations.

## Reproduce

```bash
python eval/harness.py --bot strategies/sayeed_v3.py --field demo --data demo/demo_data_holdout.csv --seeds 1-4 --starts 0-992:124
python eval/v3_ablation.py --out eval/out/v3_ablation.json
python -m sim.runner --bot strategies/sayeed_v3.py --preset moderate --sessions 1-6
python eval/scale_test.py --bot strategies/sayeed_v3.py
python demo/run_demo.py --bot strategies/sayeed_v3.py
```
