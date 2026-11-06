# Round 5 plan: the bot that maximises points (2026-11-06)

## Status (2026-11-06, 16:30 IST, branch `r5_kalp`)

| Item | State | Where |
| --- | --- | --- |
| E0 fast simulator for R5 (and R4) | done; **matches the organisers' engine exactly** | `round5/sim/` (README), `test_engine.py` |
| E1 rival field calibrated on R4 live logs | done (statistical field, not bots) | `field.py`, `field_r4.json` |
| E2 replay validation on R4 live paths | done: our bot 145k vs our real R4 ~153k; top cluster 205-223k **unexplained** (10+ hypotheses ruled out) | `experiments_log.md` |
| E3 Stage 1 arb grid | done: a = 1, b = 0.5, no hedge | `results/stage1*.csv` |
| E4 Stage 2 pricing (P0-P9) | done: flat books, **value-based bids (P4+)**, customer types, pacing, rank controller | `results/stage2*.csv` |
| New: smart/dumb flow drift | done: **+0.6-0.9M/session on the history, holdout-confirmed**, online-learnt so it switches off if absent | `experiments_log.md` |
| E6 Stage 3 robustness | done: holdout + synth x field scale 0.6/1/1.5 x rival arb 1.0/1.506/2.4 | `results/stage3_*.csv` |
| E7 failure injection | partial: delayed fills (−4%), tick quoting identical, 0 errors; not done: missing products, changed specs | |
| E8 organisers' check + live demo | done: pre-flight passed; 8-interval demo clean (no SLOW, 0 rejects, 0 penalties) | |
| Submission | `round5/final_submission/3089_round5.py` + `3089.md` | |
| Not done | ablation table (E5), r4fit rival bots, joint random search (Stage 3a), decoding the R4 top cluster | |

**Objective: points, not PnL.** P = 1,000. Each ranking is scored `((N − r)/N)² × weight` (N ≈ 23, r = 0 for 1st, dense ranking). The weights
are PnL 1,000, customer notional 500 and customer orders 500. Only teams with a positive average PnL are ranked at all. The R4 official
`points_*` columns already follow this quadratic rule (5709: 484 / 378 / 500).

Inputs: the R4 live-session logs (organisers' zip, scripts in `round5/analysis/r4_live/`), the team EDA of the R5 kit (`round5/EDA.md`),
and the R4 simulator and arena (`round4/sim/`, `round4/arena/`).

> **Deadline: Round 5 closes 6 Nov 2026, 23:59 IST (PARTICIPANTS.md §9).** §9 has a time-boxed critical path for today. Everything after it is the
> full programme, which carries on into R6-R9 (P = 2,500 each, so the same work pays 2.5x there).

---

## 1. What R4 actually taught us (organisers' live logs)

### 1.1 Where PnL comes from (7 sessions with full trades; per session)

| | 7669 (best PnL) | 5709 (R4 winner) | **3089 (us)** |
| --- | ---: | ---: | ---: |
| Total PnL | 208k | 149k | **97k** |
| Exchange gap trading, formula products | ~199k | ~189k | **~153k** |
| Exchange trading, base products | ~19k | ~21k | **~4k** |
| Exchange fees | 7.6k | 7.8k | **17.0k** |
| Customer book (marked at settlement) | −2k | −54k | **−43k** |
| Customer fills | 20 | 889 | 773 |

- **Exchange fills are at the reference price**: 0 spread and 0 impact over 377k trades. Every team can run the same arb without crowding anyone.
- The formula product's gap (exchange − resolved formula) is AR(1) with φ ≈ 0.93 per tick (half-life ~1 interval), sd ~0.4 in R4.
  The top 5 PnL teams all hold **±limit in the direction of −gap and flip when the gap changes sign** ("bang-bang").
  They make ~220k units/session at **0.93 per unit**.
- We traded **523k units at 0.31 per unit** (14k trades vs 6k for 7669). We flipped on gaps that do not cover fee + noise, and the worst of it was
  on the quiet, low-fee products (7669: +24k with 618 trades; we: +6k with 1,524).
- The settlement term (final position × (settle − last price)) is ≈ 0 for everyone. Holding to settlement is neither an edge nor a cost
  on average, but `rand()` products add variance.
- R4 history and R4 live have the same gap statistics (sd 0.41 / 0.42, AR(1) 0.93 / 0.93), so **the history is a faithful training set for the arb**.
  R5 history: 250 formula products, gap sd 0.64 (median), same AR(1) 0.93. **The R5 arb is bigger than R4's.**

### 1.2 Points arithmetic of R4 (quadratic rule, N = 23)

- PnL at the top is compressed: 231k, 230k, 228k, 228k, 218k (51-session means). One step at the top is worth ~85 points, so **every 1k/session matters**.
- Our PnL points if we had kept our flow but earned more: 180k → 425, 200k → 546, 215k → 612, 240k → 915 (instead of 68).
- With our actual flow points (417 + 417) and 240k PnL we would have scored **~1,750 and won R4 by ~390 points**.
- Dropping flow would have cost ~830 volume + orders points to gain ~43k PnL. **Arb at top level + cheap flow** is the frontier, not one or the other.

## 2. How rivals price customer RFQs (R4 inference)

105,000 customer fills over 21 sessions. Each is measured against the exchange price at fill time (`customer_fills.py`, `clearing_costs.py`).

1. **Every RFQ was filled and every winner priced through the exchange price.** The customers' hidden limit (0.05-0.25 from the exchange) never binds
   at winning prices. The winning price is set entirely by dealer competition.
2. **The clearing cost is close to a flat amount per order, not per unit or per bps.** Median cost to win (subsidy × quantity):

   | product price | size 2 | size 4 | size 10 | bps (2 / 4 / 10) |
   | --- | ---: | ---: | ---: | --- |
   | 21-157 | 18.8 | 17.2 | 28.0 | −1038 / −509 / −244 |
   | 157-373 | 18.4 | 18.4 | 29.9 | −423 / −210 / −120 |
   | 373-765 | 19.3 | 23.0 | 32.0 | −180 / −105 / −60 |
   | 765-2,034 | 22.8 | 29.3 | 51.1 | −100 / −67 / −42 |
   | 2,034-8,923 | 42.1 | 59.8 | 124.3 | −58 / −38 / −31 |
   | 8,923-21,088 | 85.5 | 139.7 | 311.8 | −33 / −26 / −23 |

   → **Cheapest orders: small sizes on cheap products (~18 per order).** → **Cheapest notional: size 10 on expensive products (~23 bps).**
3. **Rival archetypes** (per session; cost = subsidy paid vs exchange):

   | Team | Fills | Notional | Cost/order | Cost per 1k notional | Style |
   | --- | ---: | ---: | ---: | ---: | --- |
   | 5709 | 876 | 6.8M | 69.8 | 9.0 | buys everything, front-loaded, size-blind |
   | 7882 | 847 | 9.1M | **53.6** | **5.0** | tight bps (~−70 median), wins expensive products: most efficient of the big three |
   | **3089** | 800 | 7.7M | 59.3 | 6.2 | flat across price buckets |
   | 2792 | 632 | 2.1M | **19.3** | 5.7 | **order farmer**: cheap products only (≈0% of the top bucket) |
   | 8511 | 550 | 3.8M | 66.4 | 9.7 | stops after interval ~50 (budget exhausted or crash) |
   | 5624 | 425 | 0.85M | 27.1 | 13.6 | deep subsidy on cheap products |
   | 2259 | 313 | **10.3M** | 92.8 | **2.8** | **volume sniper**: flat −30 bps, wins 29% of the top price bucket. 1st in volume |

4. **Nobody priced by customer type in R4** (median bps identical for smart / dumb / normal). In R5 the smart/dumb signal is 2-3x stronger
   (EDA §6), and most rivals will probably still ignore it. Dumb flow is then a source of **orders at positive edge** that we can win.
5. **Rivals spend most in intervals 10-25** (e.g. us −236 bps, 5624 −1293) and relax later (−90 to −260 bps after interval 75). Budget
   controllers fill up early. **Buying in the second half of the session is cheaper.**
6. **Rival behaviour is visible live**: `on_customer_result` sends every RFQ's `winner`, `price`, `quantity` and `product_id` to everyone. The bot can
   keep exact running totals of every rival's orders and notional, and so knows its own volume and orders rank at every interval.
   PnL ranks are not observable. Estimate them offline (§4.5).

## 3. Bot architecture (`round5/strategies/r5_core.py` → submission `round5/final_submission/3089_round5.py`)

One file, standard library + numpy + `rfq.sdk`, no file I/O, every callback < 1 s and wrapped in try/except, all parameters as constructor
defaults. Modules:

**A. Fair-value engine.**
- Resolve all 300 rules to the 50 bases (depth up to 12; offline, embedded as a sparse matrix).
- `fair = W @ base + const`, with `rand()` at its midpoint (the exchange prices it there: gap mean ≈ 0).
- Track `gap_i = px_i − fair_i` and a per-product online gap sd, seeded from history.
- Option: blend `fair_h = fair + φ^h · gap`, the expected price after h ticks, for pricing RFQs that will be hedged later.

**B. Arb engine (the PnL core).** For each formula product, target position `T_i = L_i · s_i` with `s_i = −sign(gap_i)` when `|gap_i| > θ_i`,
otherwise hold (hysteresis):
- `θ_i = a · fee_i + b · σ_gap,i`. Grid over a, b (§5). Flip only when the expected capture over the gap's life,
  `|gap|·(1+φ+…)` ≈ `|gap|/(1−φ)` scaled by the trade-off, beats `2 · fee` for a full flip.
- `L_i` = interval limit (during the session) and the settlement limit in the closing window; option `size_frac` < 1 for noisy products.
- **Hedge the base legs**: the net base exposure `Σ_i T_i · W_i` is offset with base trades (fee 0.01), capped at base limits. Grid: hedge
  ratio 0 / 0.5 / 1 and the rebalancing band.
- Trade every tick (`hedge()` runs after every price update). One action per product per tick. Respect `max_trade_lag_versions`.

**C. Risk and limits guard.**
- Hard rule: never be over a limit at an interval boundary. Penalties go up to 1,835/unit (P264).
- Customer fills may push past limits, so the bot hedges or flattens before the next checkpoint. That has priority over arb targets.
- **Rand guard**: products whose settlement sd per unit exceeds `rand_cap` (P154, P264, P151, P136, P235, P238, P176, P201, P219, …) are flat into
  settlement, or paired (P264 + P154 cancels the rand). Grid over `rand_cap`.
- Closing window: from interval `close_start` on, move every product to within its end limit.

**D. RFQ pricing engine.** Each RFQ gets a reservation price (worst price we accept) and a bid that tries to win cheaply:
- `value(RFQ) = edge_vs_fair_h + Δpoints_orders + Δpoints_volume − risk_cost − smart_cost`
- `quote = clearing_estimate ± 1 tick` if that is within the reservation price, else the reservation price (or no quote).

  The pricing strategies to compare are in §4.

**E. Points/budget controller.**
- Turns realised arb PnL into a flow budget and sets the per-interval spend.
- Uses the live rival tallies (§2.6) to buy only what moves our volume/orders rank.
- Stops buying when the next rank is out of reach or already safe.

**F. Customer model.**
- Smart TC8R, BL2Y, PG1H; dumb YK3S, VN9G, MW1V; weak smart UD5M; the rest normal (EDA §6). Confirm on holdout.
- Online shrinkage update per id from post-fill markouts, in case live ids behave differently.
- Smart fills: hedge at once. Dumb fills: hold up to `dumb_hold` ticks within limits.

**G. Safety.**
- Eligibility first: if the session's running PnL estimate is below `floor`, stop subsidising flow (the arb keeps running).
- Per-callback timing guard: skip optional work (sweeps, learners) when time is short.

## 4. Pricing strategies to evaluate

All are expressed as a subsidy `s` (price units we give away vs `fair_h`) and judged by **points per unit cost**.

| Id | Strategy | Rule | Expected strength |
| --- | --- | --- | --- |
| P0 | Fair + edge (baseline) | quote `fair_h ± (fee + e)`; no subsidy | sets the PnL-only score; wins dumb flow and stray RFQs |
| P1 | Flat per-order subsidy | `s = c_o / qty` on cheap products only (`price < p_max`) | orders at ~18/order like 2792 |
| P2 | Flat bps subsidy | `s = β · price` on products above `p_min`, size 10 preferred | volume at ~25 bps like 2259 |
| P3 | **Two-book (P1 + P2)** | orders book on cheap products, volume book on giant products, separate budgets `B_o`, `B_v` | targets both rankings at their cheapest |
| P4 | Clearing-curve learner | estimate winning-price quantiles per (price bucket, size, side, interval phase) from `on_customer_result`; bid `q`-quantile + 1 tick when within budget | pays only what is needed; adapts to R5 rivals |
| P5 | Customer-aware | dumb: subsidy ×`k_d` (> 1); smart: ×`k_s` (< 1) or no quote for size 10; uses EDA markouts as edge | orders at positive edge |
| P6 | Rank-targeting controller | from live tallies: buy until our volume/orders rank reaches target `r*`, then hold the margin | stops overspending at a rank already won |
| P7 | Back-loaded pacing | spend weight `w(t)`: low in intervals 1-25 when rivals overpay, high later | exploits §2.5 |
| P8 | Inventory-aware | subsidy up when the fill offsets an arb or limit position (helps hedging), down when it adds to a near-limit position | free edge where the arb already wants the side |
| P9 | Giant-product guard | for products with penalty > X or rand sd > Y: quote only if the fill is hedgeable before the checkpoint (size ≤ remaining limit) | avoids penalty and settlement blow-ups |

The final bot is a combination (expected: P3 + P4 + P5 + P6 + P7 + P8 + P9 on top of the B arb engine). Each strategy is a flag, so it can be
ablated (§6, E5).

## 4.5 Points model (offline)

- The rival PnL distribution for R5 is extrapolated from R4: the arb-only cluster scaled by the R5 gap capacity (Σ L_i · σ_gap,i: R5 / R4),
  flow teams scaled by their flow spend.
- The rivals' volume/orders distribution comes from §2.3, scaled ×2 for 100 RFQs/interval. The aggressive teams probably scale their
  spend too.
- Output: a points surface `points(PnL, orders, notional)` and its gradient. That gives the marginal value of 1 order, 1M notional and 1k PnL,
  which sets `c_o`, `β` and the budget split.

## 5. Hyper-parameter grid searches

Method:
- Paired sessions (common random numbers: same seeds, same price windows, same RFQs) for every variant.
- Tune on synthetic + history rows 0-1,800, confirm on rows 1,800-3,000 (`round4/DATA_POLICY.md` applies).
- Objective = **expected points** in the arena (N = 23, quadratic rule), with constraints P(average PnL > 0) ≥ 99.5% and 5th-percentile points
  ≥ 70% of the mean.
- Stage-wise search (each stage fixes the previous one's winner, then a final joint local search):
  coarse grid → random search around the best 5 → 1-D sensitivity plots (a parameter whose optimum sits on a cliff is set back from the cliff).

### Stage 1: arb engine alone (no RFQ quoting; objective = PnL, then PnL/sd)

| Parameter | Grid |
| --- | --- |
| entry `a` (× fee) | 0, 1, 2, 3, 4 |
| entry `b` (× σ_gap) | 0, 0.1, 0.25, 0.5, 0.75, 1.0 |
| hysteresis exit (fraction of entry) | 0, 0.5, 1.0 |
| `size_frac` | 0.5, 0.75, 1.0 |
| fair model | resolved / one-level / resolved + h-step blend (h = 1, 3, 10) |
| base hedge ratio | 0, 0.5, 1.0 |
| hedge band (base units) | 0, 5, 10, 25 |
| `close_start` (intervals before end) | 1, 2, 5, 10 |
| `rand_cap` (settlement sd/unit) | 10, 50, 200, 1,000, ∞ |
| trade cadence | every tick / every 2 / every 5 |

Acceptance: on R4 live price paths (30 sessions with `exchange_prices.csv`), Stage 1 reproduces ≥ 0.9 per unit and ≥ 210k/session
(the top-5 cluster). This is the first calibration check of the simulator against reality.

### Stage 2: pricing book (arb fixed; objective = points)

| Parameter | Grid |
| --- | --- |
| orders book `c_o` (subsidy per order) | 0, 10, 15, 20, 25, 35, 50 |
| orders-book price cap `p_max` | 150, 400, 800, 2,000 |
| volume book `β` (bps) | 0, 10, 20, 30, 40, 60 |
| volume-book floor `p_min` | 2k, 5k, 10k, 50k |
| budget `B` as share of realised arb PnL | 0, 0.05, 0.1, 0.15, 0.2, 0.3 |
| split `B_o / (B_o + B_v)` | 0.3, 0.5, 0.7 |
| learner quantile `q` and step | q ∈ {0.5, 0.7, 0.9}, +1 tick vs +0.5 σ |
| pacing `w(t)` | flat; back-loaded (0.5 → 1.5); front-loaded |
| rank target `r*` (P6) | 1, 2, 3, off |
| dumb multiplier `k_d` / smart `k_s` | {1, 1.5, 2, 3} / {0, 0.5, 1}; smart size-10 decline on/off |
| `dumb_hold` (ticks) | 0, 10, 20 |
| giant-product guard thresholds | penalty > {200, 500, ∞}; rand sd > {50, 200, ∞} |

### Stage 3: joint refinement and robustness

- Random search (200 points) in a ±30% box around the Stage 2 optimum, all parameters at once.
- Robustness grid for the winner: rival population (naive / competitive / volwar / hogwar / **r4fit**), gap scale ×0.5 / ×1 / ×1.5,
  RFQs per interval 50 / 100, intervals 10 / 50 / 100, customer impact clean / default / strong, number of teams 20 / 23 / 30.
- **Pick the parameter set with the best worst-cell points**, not the best mean, unless the mean gap is > 10%.

Compute budget: a session takes ~0.1 s in the R4 sim (R5 has 1.5x the products and 2x the RFQs, so expect ~0.3 s). 30 sessions × 8 cells × 1 grid point ≈ 72 s
on 4 cores. Stage 1's full grid (~16k points) is too big, so run it as a coarse factorial on the 4 most important parameters (a, b, size_frac,
hedge ratio) and then 1-D sweeps.

## 6. Experiments (each logged in `round5/experiments_log.md` with numbers)

| # | Experiment | Done when |
| --- | --- | --- |
| E0 | **Port the simulator to R5**: 300 products, R5 specs from `r5/r5_exchange.py`, 100 RFQs/interval, R5 rules, smart/dumb impact fitted from EDA §6, `rand` draws | `test_sim.py` passes; organisers' `r5_demo.py --check-only` passes for the bot |
| E1 | **Calibrate rivals to R4** (`r4fit` population): an orders farmer (2792-like), a volume sniper (2259), size-blind buyers (5709, 3089-R4), an efficient buyer (7882), 5-7 arb-only bots (bang-bang), stragglers | the sim reproduces §2.2's clearing-cost table within ±20% and the R4 PnL ranking of the archetypes |
| E2 | **Replay validation**: run our R4 bot and a bang-bang arb on R4 live price paths | our R4 bot ≈ 150k formula arb, bang-bang ≈ 200k+ (§1.1) |
| E3 | Stage 1 grid (arb) | ≥ R4 top-cluster per-unit edge; R5 arb PnL estimate |
| E4 | Stage 2 grid (pricing), each strategy P0-P9 alone and in combination | points table per strategy |
| E5 | Ablations of the final bot (switch each module off) | each module earns its place (Δpoints > 0 with paired t > 2) |
| E6 | Stage 3 robustness | worst-cell points ≥ 70% of mean; eligibility ≥ 99.5% |
| E7 | Failure injection: 1 s timeouts, missing prices, a product removed, limits changed in `market["products"]` | the bot never raises, never breaches, degrades to the arb only |
| E8 | Organisers' check `python r5/r5_demo.py --bot round5/final_submission/3089_round5.py --check-only` and a full demo run | clean |

## 7. Decision rules for the final pick

1. Eligibility: average PnL > 0 in ≥ 99.5% of simulated rounds, under every rival population.
2. Among the eligible, maximise mean points over the robustness grid. Break ties by the worst cell.
3. Default target allocation, from §1.2 (to confirm in E4): **arb at full strength (PnL within ~5% of the arb-only cluster), plus orders and
   volume ranks 1-3 bought at ≤ ~10-15% of arb PnL.** Every 1k/session of flow spend has to buy ≥ ~1 rank in the flow rankings to beat the PnL it costs.

## 8. Risks

| Risk | Mitigation |
| --- | --- |
| R5 live gaps smaller than history | adaptive θ from the online gap sd; flow budget is a share of realised arb PnL, so it shrinks with it |
| Giant products (P264 1,835/unit penalty) | P9 guard; hedge before every checkpoint; flat into settlement |
| `rand()` settlement blow-up | rand guard / pairing (P264 + P154) |
| Rivals copy the bang-bang arb (likely after R4) | it does not crowd (no impact), so PnL is unchanged; ranks compress further, so flow points decide more |
| Callback > 1 s with 300 products and 100 RFQs | vectorised numpy, precomputed sparse W, skip optional sweeps when late |
| Smart/dumb ids different live | online per-id markout with shrinkage; start from EDA priors |

## 9. Critical path for today (deadline 23:59 IST)

| Time box | Task | Output |
| --- | --- | --- |
| 1.5 h | A + B + C: R5 rule resolution, bang-bang arb with fee/σ threshold and base hedge, limit and rand guards | `round5/strategies/r5_core.py` |
| 1 h | E0-lite: R4 sim with R5 specs/rules (the R4 sim is parameterised by spec/rules files); replay on `r5_data.csv` | arb PnL on R5 history |
| 1 h | Stage 1 coarse grid: a × b × size_frac × hedge ratio (5 × 6 × 3 × 3) on history rows 0-1,800, confirm 1,800-3,000 | arb parameters |
| 1.5 h | D: P3 two-book + P5 customer-aware + P7 back-loading + P9 guard; flow budget = share of realised arb PnL | full bot |
| 1 h | Stage 2 reduced grid: `c_o` × `β` × budget share × `k_d` (4 × 4 × 4 × 3) in the arena (competitive + volwar + hogwar) | flow parameters |
| 0.5 h | E7 + E8 checks, submission file, notes `round5/final_submission/3089.md` | submission |
| buffer 1 h | | |

Not done today (move to R6, P = 2,500): the P4 clearing learner, the P6 rank controller (simple version only if time allows), the `r4fit`
rival population (E1), the full Stage 3 robustness programme.
