# kalp_round1.py

| | |
| --- | --- |
| File | `strategies/round1/kalp_round1.py` |
| Based on | `my_strategy.py` (a rewrite; only the `quote`/`hedge` interface is shared) |
| Status | superseded by [`kalp_v2_round1.py`](kalp_v2_round1.md) |
| Created | 2026-10-18, commit `1bb2b78` ("Added Strategy for first round") |
| Round | Round 1 (demo data: A settles at its last price, B at `2*A`) |
| Inspiration | The Prosperity 4 `trader.py` we started from: known structure gives fair value, take what is clearly mispriced, skew inventory. |

## In one paragraph

A market maker that values each product at what it will **settle** at (B = 2 x A, not B's own exchange price),
chooses its markup on each request by maximising *markup x chance of winning* using a win-probability model
it learns while the session runs, hedges its customer fills with the **net** exposure across products, and adds a
separate **basket arbitrage** on B versus 2A that is held to settlement. Most of the profit is the
arbitrage plus small markups on a large number of orders; the hedging only controls variance.

## How it works

### 1. Fair value and the profit before markup ("edge")

`setup()` expands the settlement rules (`SETTLEMENT_RULES`, a copy of `settlement_rules.csv` because bots
cannot read files) into weights on the base products, e.g. `B -> {A: 2}`. For a product `p`:

- `value = constant + sum(weight x base price)` is its settlement-implied value.
- `gap = exchange price - value`: positive means `p` trades rich.

For each RFQ the bot computes `edge`, the profit per unit *before* any markup:

| Customer side | We... | `edge` |
| --- | --- | --- |
| BUY | sell | `max(-own_fee, gap - comp_fee) + inventory_skew x position/limit` |
| SELL | buy | `max(-own_fee, -gap - comp_fee) - inventory_skew x position/limit` |

`own_fee` is the exchange fee for hedging in the product itself; `comp_fee` is the fee for hedging through
its components (infinite for base products). A rich B that we sell to a customer can be covered by buying 2 A
at a settlement-consistent price, so `gap - comp_fee` can be positive: we can offer a better price than
anyone quoting off B's exchange price and still profit. The skew nudges prices so customer flow pulls
inventory back toward zero.

### 2. Choosing the markup: learned win probability

For each RFQ the bot picks the markup `m` that maximises `(m + edge + win_bonus) x P(win | m)`, subject to
`m + edge >= min_profit`. If no `m` qualifies it declines (maps the order to `None`).

`P(win | m)` comes from a `ThresholdModel`. The hidden "threshold" `T` is the largest markup that still wins
(the smaller of the best competing markup and the customer's hidden limit). Every RFQ result is a censored
observation of `T`:

| Observation | Meaning for `T` |
| --- | --- |
| Someone else won at markup `w` | `T = w` exactly |
| We won at markup `m` | `T > m` |
| The RFQ expired while we quoted `m` | `T < m` |

`P(win | m) = P(T > m)`, estimated with sorted lists and binary search. A prior of ten quantiles taken from the
demo's distribution (`PRIOR_THRESHOLDS`, weight `prior_weight` = 12 pseudo-observations) is used at the
start and fades as results arrive. Each product blends its own curve with a pooled curve (weight
`n / (n + 15)`). Curves are cached and only recomputed when a result arrives, which keeps `quote()` at
about 1 ms for 100 RFQs.

### 3. Hedging (`hedge()`)

Called after every fill and price update. In order:

1. **Basket arbitrage** (for formula products such as B). If `|gap| > entry`, where
   `entry = max(arb_entry, 1.5 x round-trip fees)`, move the basket position toward
   `-sign(gap) x arb_fraction x limit x strength`, where `strength` rises linearly from 0 at `entry` to 1 at
   `arb_full`. It only trades in the profitable direction (sell when rich, buy when cheap). Because the
   basket settles at exactly its formula, a position held to settlement earns the gap it was entered at and
   pays no exit fee. The hedge legs are traded through the base products automatically in step 2.
   If a basket position exceeds `limit_soft x limit` it is trimmed back to 70% of its limit.
2. **Net exposure hedging.** Convert every position into exposure on the base products (1 B = 2 A) and trade each
   base back toward zero once `|exposure| >= hedge_threshold`. Offsetting customer trades in A and B cancel
   for free.
3. **Leftover** exposure on a base that is at its limit is hedged with a formula product that holds it.

Trades are clamped by `_room()` so exchange trades are never rejected for `POSITION_LIMIT`, and
position-reducing trades are sent first.

### 4. Callbacks

- `on_market`: records the prices that the *previous* interval was matched at (needed to turn results into
  markups) and updates a volatility estimate.
- `on_customer_result`: feeds the win-probability model.

All entry points are wrapped in `try/except`. `quote()` returns `{}` on error (which leaves earlier quotes
live; fixed in v2).

## Parameters

| Parameter | Default | Meaning | Notes |
| --- | --- | --- | --- |
| `settlement_rules` | `SETTLEMENT_RULES` constant | Settlement formulas of the round | **Must be pasted from the round's `settlement_rules.csv`.** |
| `prior_thresholds` | demo quantiles | Starting guess of the win threshold `T` | Fitted to the demo's example opponents; real opponents will differ. |
| `prior_weight` | 12 | How many observations the prior is worth | Lower adapts faster to real opponents. |
| `inventory_skew` | 0.04 | Price shift at a full position | |
| `win_bonus` | 0.0 | Extra value per unit won (volume points) | Raising it trades PnL for orders won (see v2). |
| `min_profit` | 0.002 | Decline if expected profit per unit is below this | |
| `arb_entry` | 0.07 | Gap where arbitrage starts | Tuned on the demo (experiments log #2). Floor is `1.5 x` fees. |
| `arb_full` | 0.25 | Gap where arbitrage reaches full size | |
| `arb_fraction` | 1.0 | Full arbitrage size as a fraction of the basket's limit | |
| `hedge_threshold` | 1.0 | Hedge a base once exposure reaches this many units | Avoids fees on tiny amounts. |
| `limit_soft` | 0.85 | Trim a basket above this fraction of its limit | Causes fee-paying thrash (fixed in v2). |
| `max_markup` | 0.5 | Search range for the markup | |
| `risk_aversion` | 0.0 | Penalty on expected one-sided customer flow | Implemented but **off**; results were inconclusive (experiments log #4). |
| `tick_vol` | 0.0033 | Initial per-tick price-move guess (fraction of price) | Only used when `risk_aversion > 0`. |

## Changes from the previous version (`my_strategy.py`)

| # | Change | Why | Evidence |
| --- | --- | --- | --- |
| 1 | Fair value from settlement rules instead of the exchange price | B settles at exactly 2A, so its exchange price is a noisy estimate of its settlement value | Basket arbitrage earns about +7 to +11 per session (single-session attribution, experiments log #11) |
| 2 | Markup chosen per RFQ from a learned win-probability curve | A fixed 0.10 loses most orders; the best markup depends on the opponents and customers | 22-24 orders/session vs about 9 |
| 3 | Net exposure hedging across A and B | Avoid paying fees to flatten positions that offsetting trades cancel for free | Fees about 5 per session vs 0.6 for the baseline, but 2.5x the orders |
| 4 | Basket arbitrage held to settlement | Riskless gain with no exit fee | `arb_entry` 9 (off) gave +6.5; 0.07 gave +13.3 (32 sessions, experiments log #2) |
| 5 | Inventory skew and limit-aware trade clamping | Keep positions inside limits | Zero penalties and zero rejections in all runs with default limits |

## Results

Setup: demo data, example opponents (markup 0.03-0.20) unless stated, 1 s intervals unless stated, mean PnL,
standard error in brackets where known.

| Test | `kalp_round1` | `my_strategy` |
| --- | --- | --- |
| `demo_data`, 32 sessions, 3 RFQs | +13.3 (2.6) | +4.0 (1.5) |
| holdout, 32 sessions, 3 RFQs | +12.6 (2.5) | +7.9 (1.4) |
| holdout, 16 sessions, 5 s intervals | +11.8 (3.3) | +8.5 (2.1) |
| `demo_data`, 8 sessions, 100 RFQs | +299 | +159 |
| holdout, 8 sessions, 100 RFQs | +185 | +167 |

Against tighter opponents (104 sessions each, both data files; the markup range is each opponent's random
markup per order):

| Opponent markup | PnL | First place | Share of customer orders |
| --- | --- | --- | --- |
| 0.03-0.20 (demo default) | +10.4 (1.6) | 63% | 71% |
| 0.02-0.10 | +8.0 (1.3) | 60% | 46% |
| 0.01-0.06 | +6.9 (1.0) | 53% | 26% |
| 0.01-0.03 | +6.8 (0.9) | 49% | 19% |
| 0.005-0.02 | +6.0 (0.8) | 43% | 14% |
| 3 copies of this bot | +7.8 (1.3) | 42% | 36% |

If B did not settle on a formula (both products `LAST_PRICE`): +6.1 against default opponents but
**+0.1 against 0.01-0.06 opponents**, with about 2 orders won per session.

## Known weaknesses and risks

- **Depends on the formula.** About half of the profit is the B versus 2A arbitrage. A round without
  formula products, against tight opponents, earns about nothing and wins almost no orders.
- **Price-move risk is not capped.** Each customer fill carries one price move before it can be hedged. With
  many orders this dominates session-to-session variance (single sessions range from about -20 to +50; see
  experiments log #11).
- **Arbitrage thrash.** `limit_soft = 0.85` trims positions the arbitrage just built, paying fees both ways.
- **Arbitrage ignores the hedge legs' limits.** If the live limit on A is below 2x the limit on B, the A leg
  can exceed its limit and pay penalties (measured 0.54 per 12-interval session with A limit 30).
- **`quote()` errors leave stale quotes live** because it returns `{}`.
- **The prior is fitted to the demo's example opponents.** It adapts, but the first intervals use it.

## Before submitting

Superseded; submit `kalp_v2_round1.py` instead.

## Revision notes

- 2026-10-18: the file was first written as `mm_round1.py` and later renamed `kalp_round1.py`; no code change.
  Older notes and run names in the dashboard may still say `mm_round1`.
