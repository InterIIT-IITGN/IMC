# Round 6 plan (team 3089, branch `kalp_r6`, started 2026-11-07)

Round 6 opens the last block (Rounds 6-9 share one rule set; only products and numbers change) and is worth **P = 2,500**,
2.5x Rounds 3-5. Getting the R6 machinery right also pays in R7-R9.

## 0. What we have and what is missing

- In the zip (`r6/`): data (`r6_data.csv`, 3,001 rows = 300 intervals at 0.5 s), RFQs (`r6_rfqs.csv`, 47,534), rules
  (`r6_settlement_rules.csv`), `r6_exchange.py` (PRODUCT_SPECS, PRODUCT_GROUPS, constants), the starter bot, the demo runner,
  made-up hidden settings, `note.md`.
- **Missing:** `kit/round_kit.py` (which `r6_exchange.py` imports), the updated `rfq/` (new `rfq.sdk` helpers: `impact_cost`,
  `price_events`, `risk_groups`, `group_position`, `breach_count`, `round_info`, `intervals_left`, ...) and the new
  `PARTICIPANTS.md` "Rounds 6-9". **`python r6/r6_demo.py` cannot run until we get them.** Action for the team: get the full kit
  from the organisers.
- What we did instead:
  - `round6/sim/sdk6.py` implements the helpers from the note. It reproduces the note's worked example exactly.
  - Our bots carry their own fallbacks, so they work with or without the new sdk.

## 1. Rules that matter (from `r6/note.md`)

| Item | Round 6 |
| --- | --- |
| Session | 400 intervals x 10 price rows (0.5 s), 1,000 sessions, RFQs per interval uniform 0..300 (mean 150) |
| Products | 50 independent (A001-A050), 250 formula (depth 1-6, no constants, no rand) |
| Settlement | independent at **fair 1 interval after the close** (unseen, no impact); formulas on those |
| Customers | 12 ids, each with hidden accuracy x on the sign of its product's fair move over the next few intervals; limits a few bps of **fair** |
| Exchange | walk the book: lot i at P e^(i/k); price moves to P e^(n/k), capped (hidden cap), decays with a random half-life (mean given) |
| Fees | 2 bps of notional everywhere |
| Limits | interval (end of every interval, after matching), session (end), max_risk (after every trade/fill: penalty + breach; > 10 breaches halts the bot) for products **and 50 groups** |
| Events | announced windows on independent products; the jump (mean_abs_pct, 50/50 sign) lands at an interval start, for good |

Scoring (unchanged): average PnL > 0 is the gate. Then PnL rank (P), customer notional (P/2) and filled orders (P/2), squared rank weights.

## 2. What the data says (`round6/EDA.md`, scripts in `round6/analysis/`)

1. **Prices are clean random walks.** Gaussian ticks (kurtosis ~0), no autocorrelation, variance ratio ~1, independent legs
   uncorrelated, constant vol per product (33 bps per tick, ~105 bps per interval). There is no trend to ride (unlike R3).
2. **The formula gap arb is dead.** Gaps are ~1.8 bps (AR(1), φ 0.93 per row), below the 2 bps fee on one leg.
3. **Customers are informed or anti-informed, exactly as the note says, with a horizon of 5 intervals.** Agreement of side with
   the move from the RFQ's interval start peaks sharply at 50 rows, with nothing before and nothing after:

   | Type | ids | x (agreement at 5 intervals) |
   | --- | --- | --- |
   | smart | UU9Y, FR3J, CJ2K | 0.560, 0.556, 0.537 |
   | dumb | CE3M, TJ3G, TN8B | 0.434, 0.435, 0.452 |
   | ~neutral | AC8U, QH3B, VZ2N, SV6O, WC8J, ZB2X | 0.495-0.51 |

   The signal is a **pure sign model**: agreement is flat across move sizes. A smart RFQ is worth (2x-1)·E|r5| ≈ +16.7 bps over
   5 intervals; a dumb one -16.3 bps. It is stable in both halves, by size and by tier, and RFQs on formula products are
   equally informative about their legs.
4. **The aggregated RFQ stream predicts every product.** Projecting each RFQ onto the independent legs (Gaussian projection,
   remaining fraction over the 5 intervals) gives corr 0.12 with next-interval returns, slope 0.98 (calibrated), predicted sd
   13 bps per interval. A cost-free ±100 book would gross ~170k over the history.
5. RFQs are uniform over customers, products (300) and sizes (2/4/10). Mean notional 2,645; formula products carry 85% of it.

## 3. Where the money and the points are

- Every RFQ is visible to every dealer **at the start of its interval**, before any of its informed move. So the signal is
  public, and it can be used two ways:
  - (a) **Price customer quotes off the expected value**: fair × (1 + expected move to the horizon). Dumb and neutral flow on
    the right side becomes cheap alpha inventory with no impact cost; we can quote through fair and still make money.
  - (b) **Trade the exchange** toward alpha targets. This is impact-limited: the cost-optimal size per signal is only
    ~k·(m − fee)/γ units, about 5-15 lots.
- Customers are the cheapest liquidity there is (no impact, no fee). The exchange is for limits and for topping up alpha.
- Risk: scoring averages PnL over 1,000 sessions, so we are close to risk-neutral. Variance matters only through the
  eligibility gate, and with 1,000 sessions the mean is very well determined. Holding inventory is fine. Penalties,
  breaches and halting are not.
- Volume and orders are half the points. The alpha-priced quote wins a lot of flow by construction (v1 already fills 7x what
  the starter fills).

## 4. Architecture of our bots

1. **Fair value**: screen price less our own estimated impact (log impact per trade, decayed with the mean half-life). Option:
   for formula products, blend with the formula on the legs (robust to rivals' impact on the product).
2. **Signal engine**:
   - Per independent leg, a buffer A[k] holds the expected log return during each future interval. Each RFQ adds
     s(2x−1)·sqrt(2/π)·σ_p,5 projected by β_{p,i} σ_i² / σ_p², spread over its 5 intervals.
   - Customer x is learned online with a Beta prior centred on the history value. Unknown ids start at 0.5, so the bot
     still works if the live roster changes.
3. **Quoting**:
   - Reservation R = fair·(1 + w_α·m_p) − skew(inventory) ± unwind cost.
   - Quote = R ± margin − points bonus, clipped to the customer's possible limit band.
   - Capacity: assume the worst case (every same-direction quote fills) and keep it inside cap_frac × the interval limit and
     the max_risk of the product and every group it belongs to. Fill the best value first.
4. **Exchange**:
   - Limits: trade back inside the interval limits; work toward the session limits over the last intervals; hedge only in the
     closing window.
   - Optional alpha book on independent legs (and formula products) with a quadratic impact model.
5. **Safety**: breach counter guard, every callback wrapped, numpy-vectorised, < 50 ms per call at 300 RFQs.

## 5. Strategies to develop and compare (several, not one)

| Id | Idea |
| --- | --- |
| S0 | organisers' starter (baseline: fixed 12 bps edge, flatten everything) |
| S1 `v1` | alpha-priced quoting, inventory held, exchange only for limits |
| S2 `v1 book` | S1 + exchange alpha book on independent legs |
| S3 | S2 + book on formula products (more capacity: 250 products with their own limits) |
| S4 | "flatten": alpha-priced quotes, but every fill hedged on the cheapest legs (low variance; tests whether holding pays) |
| S5 | **competitive learner**: margin chosen to maximise (price − R)·P(win) from the observed clearing prices (we see every winning price) plus a points bonus |
| S6 | volume/orders maximiser under a PnL floor: quote at R with negative margin on neutral flow; budget controller |
| S7 | event-aware: shrink limits and margins around announced windows; use informed RFQs as event-direction signals |

Each one is a parameter set or a body variant built into a single file by `round6/strategies/build.py`.

## 6. Simulator (`round6/sim/`) and its assumptions

Validated by `python -m round6.sim.test_sim6` (11 checks pass: impact walk = sdk formula, fees, interval and session
penalties, max-risk breaches and halting, group breaches, customer accuracy, RFQ counts, vol).
Assumptions to re-check when the full kit arrives:

1. RFQs are visible at the interval's first row and matched at its end against fair. Quotes are refreshed on row 9 (or every
   row with `quote_every=tick`).
2. Customer side = sign(fair[t+5] − fair[t]) with prob x, from the interval start. Limits are U(3, 25) bps of fair (the demo
   value).
3. Impact cap linear in log k between 0.3% (most liquid) and 1.2% (demo values). Half-life lognormal σ 0.4. Damping 1% to
   formula products.
4. 10 events per session, window 3, mean 0.5-1.5%, exponential sizes (the live count and size are unknown).
5. A 4-row closing window (hedge only), settlement 10 rows after it.
6. Rival field: one best rival quote per RFQ by customer type (scenarios none / naive / tight / informed / fierce / brutal).
   Rivals do not trade the exchange unless `rival_impact` is set.

## 7. Experiment programme

1. Baselines: S0 vs S1 vs S2 on synth 400 intervals, many sessions (sd ~10k per 100 intervals, so use 48-120 sessions and paired
   seeds), plus the history replay.
2. Sweep the core knobs: w_α, margin, skew, cap_frac, book γ / size, unwind_w, end handling.
3. Field robustness: every field scenario. Customer robustness: acc_mult 0.5 / 1.5, horizon 3/5/7, unknown roster
   (learning only). Market robustness: vol 0.7 / 1.3, cap 0.5x / 2x, limit band, events 3x larger, rival impact noise.
4. Points: estimate rank-relevant quantities (PnL, notional, orders) and choose the volume/PnL trade-off. Prefer robust
   settings over the sim optimum.
5. Shared arena: our variants in the same sessions (they compete for flow and share impact), to see crowding.
6. Timing and safety: max call time at 300 RFQs; zero-RFQ intervals; halting never happens.
7. Log everything in `round6/experiments_log.md`.

## 8. Risks

- **Unknown live parameters** (horizon, accuracies, limit band, impact cap, events): the learner covers accuracy; horizon and
  the others are covered by robustness sweeps.
- **Rivals' impact pollutes the screen price.** Customers use fair, so a quote off an impacted screen can be badly through
  fair. Mitigations: the legs-formula fair for formula products, rival-impact stress tests, conservative through_max.
- **Crowded alpha**: every team can see the same RFQs. The exchange book then pays the rivals' impact, so it must stay
  modest.
- **Eligibility cliff**: hold expected PnL well above 0 in the worst field; check p(loss) per session.
- **Timing / engine differences**: when the full kit arrives, run `r6_demo.py --check-only` and the zero/max RFQ modes on
  every candidate.

## 9. Status

- [x] Kit imported, branch `kalp_r6` pushed
- [x] EDA: prices, formulas, customers (horizon 5, accuracies), aggregated-signal backtest
- [x] Fast simulator + sdk shim + tests
- [x] S1/S2 first runs (v1: 3.4k / 10.2k per 100 intervals vs starter 1.7k, informed field)
- [ ] Sweeps, variants S3-S7, robustness, points model, shared arena (see `experiments_log.md`)
