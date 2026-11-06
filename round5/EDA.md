# Round 5 kit: exploratory analysis (2026-11-06)

Script: `python round5/analysis/eda_r5.py` (`--round 4` runs the same report on R4, where the customer types are given, to check the method).
All numbers below use the full history (3,001 ticks, 300 intervals). Nothing here has been fitted into a bot yet.

## What changed from R4

| | R4 | R5 |
| --- | --- | --- |
| Products | 200 (30 base + 170 formula) | **300 (50 base P001-P050 + 250 formula)** |
| Formula nesting | mostly depth 1-2 | **depth up to 12**, median 6 base legs after resolving, max 39 |
| RFQs per interval | 50 | **100** (sizes 2/4/10, equal; BUY/SELL 50/50) |
| Customer types | given in `r4_participant.py` | **not given** (12 new ids; `CUSTOMER_EDGE` is left for us to fill) |
| Exchange code | | same engine (`kit/replay_exchange.py`, `ReplayCustomers`, hidden limit offset 0.05-0.25); only `PRODUCT_SPECS` differs |

## 1. Base prices (P001-P050): random walks, no trend

- Levels 52-213, tick sd 0.12-0.90 (19-49 bp per tick). Kurtosis ~3, no jumps (0 moves > 5 sd in 150k).
- **No drift**: variance ratio 1.06 (10 ticks) and 1.11 (100 ticks); first-half vs second-half drift correlation -0.07; 100-tick move autocorrelation -0.001.
  The R3 trend book has nothing to work with (as in R4).
- **Independent**: mean cross-correlation of tick returns 0.001, PCA flat (no common factor). Inventory in different bases does not diversify by sharing a factor, and it does not offset either.
- One oddity: **P007** has tick autocorrelation +0.09 and VR 1.9-2.0 (z-move +2.8), and P013 leads P007 by one tick (corr 0.07). P007 is the base used most (128 formula products). Small, but worth a check on holdout.

## 2. Formula products: exchange price = fair + AR(1) gap

Fair value = resolved formula on base exchange prices, with rand() at its midpoint.

- Gap mean ≈ 0 (median -0.006): **the exchange prices rand() at its midpoint**.
- Gap AR(1) **0.93 for every product** (0.91-0.95), half-life **~10 ticks = one interval**, whatever the depth. Same tick: corr(d_price, d_fair) = 0.985; no lead-lag either way.
- Gap sd grows with depth: 0.14 (depth 1) → 0.4 (2) → 1.0 (4) → 4.4 (8) → 14-22 (10-11). Gap sd / fee: median 15x, min 2x.
  The formula-fair edge from R2/R4 is still there, and largest on the deep, expensive products.
- Capacity is small: 131 of 250 formula products have limits of **5 at settlement / 10 during** (fee 0.05), the rest 10-25.

## 3. Settlement rand(): a few products can wipe out a session

- 50 formula products have a rand() term; with propagation, 122 products carry some settlement uncertainty.
- Largest settlement sd per unit: **P154 and P264 2,150**, P151 952, P136 635, P235 452, P238 450, P176/P201/P219 337.
  Five units of P264 at settlement have sd ~10,750: on its own that could push average PnL ≤ 0 and lose all points.
- **P264 = P142 - P154 + 217143**: its rand is P154's with the opposite sign. Long P264 + long P154 has no rand (= P142 + 217143).
- The exchange prices rand at its midpoint and every product is tradable, so these positions can be flattened at fair before the close (fee 0.05).
- 14% of RFQs are on products with rand sd > 10, 4% on products with rand sd > 100.

## 4. Specs: penalties are ~1% of price

- Base: limits 50 end / 100 during, fee 0.01, penalty 0.5-2.0.
- Formula: limits 5/10/15/20/25, fee 0.02-0.05, **penalty proportional to price (corr 1.00)**: P264 1,835 per unit, P165 1,242, P192 618.
  A customer fill of 10 on P264 is 5 over the end limit and 0 over the during limit: if not hedged before a checkpoint it costs ~9k.

## 5. RFQ flow and notional

- 100 per interval, spread evenly over products (71-133 per product) and customers (2,400-2,600 each). Each customer trades all 300 products.
- No side persistence per customer/product (P(same side as last) ≈ 0.5); net signed units per interval sd 62, ac1 0.07.
- **Notional is almost all formula (99.6%) and very concentrated**: 2 products give 25%, 10 give 50%, 38 give 80%.
  P264 (price 182k) 13.6%, P165 (129k) 11.4%, P154 5.2%, P133 4.2%, P192 4.1%. All have limits of 5 and penalties of 500-1,800 per unit.
  **The volume ranking is decided on the giant products, and the orders ranking on everything.** The cheapest volume is on the expensive
  products with no rand (P165, P133, P273, P110, P131, P142), hedged straight away.

## 6. Customers: three smart, three dumb, the signal is strong and stable

Signed move of the RFQ product's exchange price after the RFQ (positive = the customer's way), in units of that product's tick sd:

| Group | Ids | +10 ticks | +20 | +50 | +100 | t at +20 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| smart | **TC8R, BL2Y, PG1H** | +0.31 | +0.53 | +0.45 | +0.47 | +6.2, +5.6, +4.1 |
| dumb | **YK3S, VN9G, MW1V** | -0.22 | -0.50 | -0.44 | -0.43 | -5.2, -5.6, -4.5 |
| weak smart? | UD5M | +0.14 | +0.28 | +0.35 | +0.44 | +2.9 |
| unclear | XF7A | -0.06 | -0.05 | -0.38 | -0.26 | -0.5 (-2.4 at +50) |
| normal | EK6B, JH4X, LR8E, QS3Z | ≈0 | ≈0 | ≈0 | ≈0 | \|t\| ≤ 1.5 |

- **Stable**: per-customer correlation between the first and second half is 0.94 (R4: -0.08). No move before the RFQ (prev10 ≈ 0), so it is not customers chasing a past move.
- **The move builds over ~20 ticks (2 intervals) and then stays** (permanent impact, about 9 bp of price).
- **It scales with size**: smart +0.06 / +0.48 / +1.06 tick-sd for sizes 2 / 4 / 10; dumb -0.20 / -0.42 / -0.86.
- On formula RFQs the resolved fair (the base legs) moves as much as the product's own price, so smart/dumb flow moves the **base products** behind it.
- Same 3/3/6 split as R4's given types. The R4 history showed those types only faintly (best t: CJ4N -2.9, AU3P +1.8), so R5's signal is about 2-3x stronger.

What it means in money: median RFQ product tick sd is 1.1, so a smart size-10 fill costs about 1.1 per unit if held 20 ticks, much more than a normal edge.
About 40% of the move comes after +10 ticks (the end of the interval), so hedging a smart fill at once saves part of it. A dumb fill held 2 intervals instead earns about 0.5 tick-sd per unit.

## Implications for the R5 bot (to discuss)

1. `CUSTOMER_EDGE`: wide or decline for TC8R/BL2Y/PG1H (size 10 most of all), tight or through-fair for YK3S/VN9G/MW1V (cheap volume and orders,
   positive edge), base edge for the rest; UD5M slightly wide. Check on holdout rows before fixing the numbers.
2. Hedge smart fills at once; let dumb fills ride for ~2 intervals within limits.
3. Smart/dumb flow is a signal whether or not we fill it: the signed smart units on each base leg predict the next ~20 ticks.
   Trading base legs with it costs 0.01 per unit against an expected ~0.1-0.3 tick-sd: a possible PnL cushion (the arb's role in earlier rounds).
4. Volume = the giant products. Quote them aggressively but hedge every fill before the next checkpoint (penalty ~1% of price per unit beyond limit).
5. Never carry P154/P264/P151/P136/P235/P238/P176/P201/P219 into settlement; flatten them (or pair P264 with P154).
6. Fair = resolved formula (depth up to 12) plus a gap that reverts with a half-life of one interval: blend the exchange price with the formula by horizon.
