# Round 5 market thesis

Sources: the R5 kit and the official R4 sessions.
- R5 kit:
  - `r5/r5_data.csv`: 3,001 price rows, 0.5 s ticks, 10 per interval;
  - `r5/r5_rfqs.csv`: 30,000 RFQs, 300 intervals × 100;
  - the settlement rules and product specs.
- Official R4 sessions: what live sessions add to the history.

Reproduce with `python round5/analysis/r5_structure.py [graph|bases|gaps|returns|customers|intraday]`. It reports every
statistic on the whole history and on each half (rows 0-1500 and 1500-3000). A relation is called **stable** only when it
holds in both halves.

## The thesis in one paragraph

The R5 market has three parts. **Fifty independent, Gaussian random walks** with a weak positive momentum. **250 products
that are exact linear functions of them**, each priced off its formula by an independent AR(1) residual (phi 0.933, sd 0.05%
of price). And **12 customers, of whom about 9-10 carry information**: after their RFQ the price moves with (smart) or
against (dumb) their side.

There is no other structure: no cross-asset correlation beyond the formulas, no lead-lag, no volatility regimes, no fat
tails, no intra-interval pattern, no mean reversion of levels. So the market has four sources of profit:
1. **gap reversion** (fully specified, already captured);
2. **base momentum** (weak per tick, large capacity, in the submission);
3. **customer information** (identified here, *not used by our submission*);
4. the **rank points from orders and notional** (now a sized budget).

## 1. Structure: the formula graph

| Fact | Value |
|---|---|
| Products | 50 base (LAST_PRICE), 250 formula |
| Depth of formula products | 1: 77, 2: 36, 3: 21, 4: 17, 5: 22, 6-8: 45, 9-12: 32 (deepest 12) |
| Direct parents per formula product | mean 2.7, max 5; 31% use only base products |
| Products nobody references | 124 of 250 (leaves) |
| Base legs after resolving | mean 9.8, max 39; 63% of products have a short leg (negative loading) |
| Price levels | bases 62-179; formula median 981, p90 12,233, max 183,508 (P264) |
| Constant share of formula price | median 19%, p90 89% |
| Loading matrix W | full rank (50). First component 25%, then 7%, 5%, 4%: no single "market" direction |
| Base usage | P007 is in 128 products, P018 in 5 |
| rand() terms | 50 primitive, reaching 122 products. Settlement noise sd median 5.8, max 2,150 (P154); median 0.3% of price, p90 2.9% |

**Implication.** Every formula product is a known basket of bases plus a constant. Their prices span four orders of
magnitude, so every risk and every edge must be measured per dollar, not per unit.

## 2. Base products: independent random walks with weak momentum

| Test | Result | Stable? |
|---|---|---|
| Tick log-return sd | 0.2%-0.5% (median 0.3%) | yes |
| Tails | excess kurtosis −0.10 to +0.10: Gaussian | yes |
| Autocorrelation | +0.006 at lags 1, 2 and 5 (t +2.0, +1.7, +2.3), ~0 at lag 10 | weak, same sign in both halves |
| Variance ratio | VR10 1.05, VR50 1.10, VR100 1.10 (>1: trending) | yes |
| **Momentum** (sign of an EWMA of past moves) | half-life 10: +0.012 tick-sd per tick, t +3.8, 72% of bases; half-life 50: +0.009, t +3.6; half-life 200: t +1.3 | **yes** (both halves positive) |
| Cross-correlation, 1-tick | mean +0.001, sd 0.0188 vs noise 0.0183: none | yes |
| Cross-correlation, 10-tick | top eigenvalue 2.6-2.7 vs noise edge 2.5; 70% of bases load the same way | weak common factor, both halves |
| Lead-lag (base i leads j by 1, 2 or 5 ticks) | sd 0.0189 vs noise 0.0183: none | yes |
| Volatility clustering | corr(abs return, previous abs return) ~ +0.01: none | yes |
| Level mean reversion | slope ~ −0.001: the small-sample bias of a random walk, not real | n/a |
| Drift persistence | drift sign agrees between halves for 52% of bases: drifts do not persist | yes |

Live R4 sessions had **stronger** momentum than their history: t +5.6 to +8.2 across 32 sessions against +4.1 in the R4
history. The R5 history (t +5.6 pooled) is at least as trending as R4's.

**Implication.** Price action on the bases can't be forecast, apart from a short-horizon trend (half-life 10-50 ticks).
Momentum is the only base-price signal; it pays per tick at about 1% of a tick sd. Its value comes from capacity: base
limits are 100 units during an interval, and a base moves about 122 dollars per interval at the limit.

## 3. Formula products: deterministic baskets plus an independent AR(1) residual

| Test | Result | Stable? |
|---|---|---|
| Price change vs fair-value change, same tick | corr median 0.985, **beta 1.000** (p10 0.996, p90 1.005) | yes |
| Lagged response (fair change at t vs price change at t+1, t+2, t+5) | ~0.01-0.02: **no lag**. The price reprices instantly | yes |
| Local residual e (price − local formula on parents' prices) | AR(1), phi 0.924-0.941 (median 0.934) | yes |
| AR(2) term | median −0.002: AR(1) is the whole process | yes |
| phi by depth | 0.931-0.937 at every depth | yes |
| Residual size | **sd = 0.049% of price** (80% of products in 0.045-0.053%); corr(sd, price) +1.000 | yes |
| Residual distribution | excess kurtosis ~ −0.07, mean ~0: Gaussian, unbiased | yes |
| Total gap G (fair at the bases − price) | phi 0.933; sd 1.0-1.8 × the local residual (parents' residuals add up down the tree) | yes |
| Cross-product residual innovations | sd 0.0182 vs noise 0.0183, max 0.074: **independent** | yes |
| Parent-child innovations (260 links) | mean 0.000: independent | yes |
| Gap opening vs base moves | corr(abs gap change, abs fair change) ~0: gaps don't open on base moves | yes |
| Gap predictability | corr(G, change over h) = −0.18 / −0.38 / −0.50 / −0.62 at h = 1 / 5 / 10 / 20, **exactly** the AR(1) value | yes |

Base legs explain 97% of a formula product's tick change (p10 88%), and 99.6% at 100 ticks. Once the legs are removed,
products are uncorrelated (median +0.005).

**Implication.** The gap is fully specified: one parameter (phi 0.933, half-life ~10 ticks) and one scale (0.05% of price).
Nothing in the history predicts it better than the AR(1). The book's job is to size, net and pay fees.

Economics (from `r5/r5_exchange.py` PRODUCT_SPECS):
- formula fees 0.02-0.05 per unit;
- formula limits 10-50 during an interval and 5-25 at the end;
- a 1-sd gap's expected reversion over 10 ticks pays 1.2× / 3.9× / 51× the round-trip fee at p10 / p50 / p90;
- gap dollars at the limit (gap sd × interval limit) are 4 / 10 / 102 at p10 / p50 / p90, about 11k in total.

So **the gap edge sits in the expensive, deep products**. For the cheapest decile, fees eat most of it.

Live caveat (R4): live gaps were linked and behaved differently from the history; the synthetic sim overstated book PnL
~2.5×. Judge any book change on the real-R4 replay, not on synthetic R5 sessions.

## 4. Customers: a population of informed and uninformed ids

| Fact | Value |
|---|---|
| Flow | 100 RFQs per interval; 12 ids at 8.0-8.7% each |
| Sides | 49-52% buy for every id |
| Sizes | 2 / 4 / 10, equal thirds |
| Products | uniform (sd 9.9 per product vs Poisson 10.0); bases get 17% = their share |
| Herding | net buys per interval sd 9.5 vs 10.0 if independent: none |
| Gap seeking | side agrees with the gap's sign 49-52% for every id: customers ignore gaps |
| Repeat product | 0.1-0.5%: no runs |

Markout: the side-signed move of the RFQ's product, in tick sd units, after the RFQ.

| id | mk10 | mk50 | mk100 | t (50) | base legs mk50 | half 1 / half 2 | Class |
|---|---:|---:|---:|---:|---:|---|---|
| TC8R | +0.36 | +0.47 | +0.42 | +3.0 | +0.28 | +0.58 / +0.36 | **smart** |
| BL2Y | +0.33 | +0.46 | +0.57 | +2.9 | +0.29 | +0.42 / +0.51 | **smart** (our bot's estimate had it) |
| PG1H | +0.23 | +0.40 | +0.43 | +2.5 | +0.28 | +0.57 / +0.23 | **smart** |
| UD5M | +0.14 | +0.35 | +0.44 | +2.3 | +0.24 | +0.30 / +0.41 | **smart** (our bot's estimate had it) |
| QS3Z | +0.09 | +0.21 | +0.09 | +1.4 | +0.19 | +0.07 / +0.34 | smart? |
| JH4X | −0.02 | +0.08 | +0.07 | +0.5 | +0.04 | +0.17 / −0.01 | neutral |
| LR8E | −0.01 | −0.01 | +0.23 | −0.1 | −0.04 | +0.10 / −0.12 | neutral |
| EK6B | +0.02 | −0.18 | −0.16 | −1.1 | −0.07 | −0.14 / −0.23 | dumb? |
| VN9G | −0.28 | −0.27 | −0.01 | −1.8 | −0.18 | −0.28 / −0.27 | dumb (our bot's estimate had it) |
| XF7A | −0.06 | −0.38 | −0.26 | −2.4 | −0.24 | −0.57 / −0.19 | **dumb** |
| YK3S | −0.29 | −0.52 | −0.78 | −3.3 | −0.29 | −0.56 / −0.47 | **dumb** |
| MW1V | −0.10 | −0.53 | −0.51 | −3.3 | −0.31 | −0.58 / −0.47 | **dumb** (our bot's estimate had it) |

- **The effect is real as a population.** 9 of 12 ids have |t| > 1.8, where chance would give about 1. Every id keeps its
  sign in both halves except JH4X and LR8E, the two neutrals.
- **The information is about the bases.** The move shows in the RFQ product's base legs (+0.24 to +0.31 for smart). It
  builds over ~50 ticks and persists to 100. Taking the flow in a product means a move in its legs.
- **Aggregate flow is weak.** All customers' net flow mapped to bases has corr +0.013 with the next 50-tick base move
  (noise 0.008). The smart and dumb ids cancel each other in aggregate.
- **Validation and its limit.** Run on the R4 history, the same method found CJ4N dumb (t −3.0) and ZE1K and AU3P smart, all
  published types. But it missed WX2F and RT3B, and GY8M flipped sign between the R4 history (+1.8) and the live R4
  sessions (−2.2). Trust |t| ≥ 2.3 (TC8R, BL2Y, PG1H, UD5M smart; MW1V, YK3S, XF7A dumb); treat the rest as uncertain.
- **Our R5 submission has `'types': {}`.** Its quoting charges a smart customer the same as a dumb one. It also files
  learned clearing prices without the type, so smart and dumb RFQs share one learned price.

## 5. Inside the interval

The tick-change variance by tick position is 0.97-1.03. The mean absolute gap is 0.799-0.801 at every position. No drift
pattern appears. Timing inside an interval doesn't matter.

## 6. What live sessions add (official R4)

- **Length.** Sessions were 100 intervals. Local tools defaulted to 10 and understated PnL ~10× (`local_vs_official.py`).
  The R5 sim default is now 100.
- **Momentum** was stronger live than in the history.
- **The leaders' book.** Five top teams held near-identical positions. They earned ~120k per session from base exposure on
  shallow products, which we could reproduce only to 77%.
- **Customer flow cost us −48k per session** in price paid, not adverse selection. It buys the order and notional points.

## Edges and what to do with each

| # | Edge | Evidence | Status in `3089_round5.py` | Next action |
|---|---|---|---|---|
| 1 | Gap reversion (AR(1), phi 0.933, 0.05% of price) | exact, both halves | core of the book | none; it's on its plateau |
| 2 | Base momentum (half-life 10-50) | t +3.6-3.8 history, stronger live | in (mom_hl 50, beta 0.1) | maybe test mom_hl 20-30 on the R4 replay |
| 3 | **Customer information** (4 + 3 strong ids) | t 2.3-3.3, both halves, mechanism through bases | **unused** (`types` empty) | put the 7 strong ids in MODEL types; test on the R4 replay with R4's published types as the analogue |
| 4 | Order and notional rank points | R4 replay: spend 0.55 → 1,068 pts vs 967 | in | watch the field |
| - | Cross-asset correlation, lead-lag, volatility regimes, intraday timing, level reversion, gap seeking | none found | - | don't build on them |

Risks:
- this is a single history;
- customer ids at |t| < 2.3 can flip between history and live (GY8M in R4);
- the 10-tick base factor is barely above noise;
- gap behaviour live may differ from the history, as in R4.
