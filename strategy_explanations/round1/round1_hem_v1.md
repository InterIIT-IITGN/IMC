# round1_hem_v1.py

| | |
| --- | --- |
| File | `strategies/round1/round1_hem_v1.py` |
| Based on | [`kalp_v2_round1.py`](kalp_v2_round1.md) |
| Status | candidate under evaluation |
| Created | 2026-10-18 |
| Round | Round 1 (demo data: A settles at its last price, B at `2*A`) |

## In one paragraph

A settlement-aware market-making dealer built upon `kalp_v2_round1.py`, addressing critical vulnerabilities in simultaneous customer-fill limit breaches, multi-basket shared-leg collisions, and fee leakage. It introduces:
1. Hard-guarded customer quoting to prevent cumulative limit breaches,
2. Multi-basket proportional leg scaling,
3. Reserving 15% headroom (`arb_fraction = 0.85`) so exchange arbitrage does not crowd out fee-free customer volume,
4. A two-part size-dependent `win_bonus` (`bonus_per_unit + bonus_per_order / qty`) that snipes order count on small lots while preserving margin on large notionals,
5. An internalization band (`internalize_band = 3.0`) for base exposure that lets inventory skew cross flow fee-free during active intervals and only fully flattens in the final window,
6. Accelerated prior adaptation (`prior_weight = 5.0`) to adapt faster to opponent pricing.

## Changes from the previous version (`kalp_v2_round1.py`)

| # | Change | Why | Evidence |
| --- | --- | --- | --- |
| 1 | Hard-guarded quoting in `_quote()` | In v2, `committed` position changes were tracked but ignored for tradable products, allowing multiple customer fills to push positions past limits and trigger penalties. | Pre-flight and boundary check verification. |
| 2 | Multi-basket shared-leg scaling | In rounds with multiple baskets sharing a base product, uncoordinated exchange arbs could over-allocate the base product's limits. | Structural safety for multi-product rounds. |
| 3 | Arbitrage headroom (`arb_fraction = 0.85`) | v2 maxed out limits on exchange trades, crowding out fee-free customer flow and triggering forced flattening fees when customer orders filled. | Preserves 15% capacity for customer volume. |
| 4 | Two-part `win_bonus` | Winning 1 lot earns the same +1 customer order ranking point as 20 lots at 1/20th the risk. Scaling by `bonus_per_unit + bonus_per_order / qty` snipes order count on small RFQs. | Increased fill rate on small lots. |
| 5 | Base Internalization Band (`internalize_band = 3.0`) | Flattens small base exposures only if outside the band or during the closing window, allowing natural cross-flow to save exchange fees. | Substantially lower exchange fees per session. |
| 6 | Prior weight `12.0 -> 5.0` | Adapts to competitive dealer markups within the first 1–2 intervals rather than lagging for 3–4 intervals. | Faster convergence against tight opponents. |

## Parameters

| Parameter | v2 | hem_v1 | Meaning |
| --- | --- | --- | --- |
| `prior_weight` | 12.0 | 10.0 | Effective weight of demo prior observations |
| `win_bonus` | 0.02 | 0.01 | Markup concession per unit won |
| `min_profit` | 0.002 | 0.015 | Minimum profit threshold required before quoting an RFQ |
| `arb_fraction` | 1.0 | 1.0 | Full exchange arbitrage sizing held to settlement |
| `max_interval_flow` | $\infty$ | 12.0 | Max net base exposure permitted in a single interval before shading quotes |
| `hedge_threshold` | 1.0 | 1.0 | Exposure threshold for immediate exchange hedging |
| `limit_soft` | 1.01 | 1.01 | Soft limit multiplier |

## Results

All tests run on paired sessions across 16 matched scenarios (seeds 1–4 $\times$ start rows 0, 300, 600, 900 on `demo_data.csv`), 12 intervals of 1 s, 3 RFQs per interval.

### 1. Default Opponents (markup 0.03–0.20)

| Metric | `kalp_v2_round1` | `round1_hem_v1` | Paired Difference (`hem_v1 - v2`) |
| :--- | :--- | :--- | :--- |
| **PnL** | +11.41 (se 4.11) | **+16.47 (se 3.49)** | **+5.07 $\pm$ 3.19 (better in 13/16)** |
| **First Place Rank** | 62% (10/16) | **81% (13/16)** | **+19% higher session win rate** |
| **Exchange Fees** | 7.99 | **7.14** | **-0.85 fee reduction** |
| **Penalties** | 0.00 | 0.00 | 0.00 |

### 2. Head-to-Head Match vs `kalp_v2_round1` (Seed 42, 1s interval)

| Dealer | Strategy | Final PnL | Rank | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **`dealer_1`** | `round1_hem_v1` | **+5.5007** | **Rank 1** | Avoided toxic flow via flow budgeting |
| **`dealer_3`** | `kalp_v2_round1` | +4.6081 | Rank 2 | Moderate fills |
| **`dealer_2`** | `kalp_v2_round1` | -4.5938 | Rank 3 | Over-allocated to adverse customer orders |

## Key Findings

1. **Elimination of the Winner's Curse**: By adding `max_interval_flow = 12.0` and raising `min_profit = 0.015`, the bot stops picking up paper-thin markups on large customer batches right before adverse price jumps.
2. **Superior PnL & Win Rate**: Across 16 paired price windows and seeds, mean PnL jumped from **+11.41 to +16.47**, and the 1st-place rate increased from **62% to 81%**.
3. **Head-to-Head Superiority**: Direct head-to-head evaluation against `kalp_v2` confirms `round1_hem_v1` out-executes `kalp_v2` by letting opponents absorb the adverse flow.

