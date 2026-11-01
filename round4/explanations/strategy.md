# Round 4 strategy (3089_round4.py = kalp_r4_v2)

Format (organiser): 50 RFQs/interval, 100 intervals/session, 100 sessions. P = 1,000.

## The assets
- P001-P030: independent random walks (cross-correlation 0.000), per-tick log sd 0.2-0.47%, no drift or momentum (variance ratio ~1.1, EWMA t ~0.3). Settle at last price. Price 50-200.
- P031-P200: linear formulas of other products (chained down to P001-P030, up to 26 legs), many with a constant and/or rand(lo, hi) drawn once per session. Exchange price = formula on the legs with rand at its mean, plus a gap that mean-reverts fast (AR(1) phi 0.93/tick, median sd 0.4, up to 12 for the biggest products). Prices 70 to 17,000. Limits 5-25 end (10-50 during), fees up to 0.05, penalties up to ~199 per unit.
- Flow: 12 customers, equal shares, uniform over the 200 products (~75 RFQs per product per 300 intervals), sizes 2/4/10. Smart (AU3P, WX2F, ZE1K) move price their way ~0.15 tick-sd over 30 ticks; dumb (CJ4N, DQ2W, RT3B) the other way, a little less.

## What the bot does
1. Fair value = settlement formula on the exchange prices of the legs (rand at mean). Edge scale = per-tick price sd of that fair.
2. Quotes every RFQ slightly through fair (R3 rule). The v2 controller counts our orders and notional against the best eligible rival (rivals giving away > 150 sd-units per interval are ignored as future-ineligible) and raises or lowers the subsidy (per-order term ~1/size, per-notional term) in steps of 0.2 every interval; a clearing-price learner stops us paying more than the winner did; a PnL guard cuts the subsidy if PnL drops.
3. Smart customers are quoted 0.15 sd wider, dumb 0.05 sd tighter.
4. Hedges every fill in the product itself back inside 45% of the during-session limit (to 15%), 50% of the end limit in the closing window; trades only when the gap pays unless the position is near a hard limit; never trades further past a limit.
5. Gap arb: when exchange price differs from formula fair by more than the fee, holds up to 80% of the end limit toward the cheap side, scaled by gap size; held into settlement (no fee, gap closes to zero).
6. No trend book (R4 has no drift).

## R3 vs R4
| | Round 3 (3089_round3) | Round 4 (3089_round4) |
| --- | --- | --- |
| Products | A, B (last price), C = A + B | 30 base + 170 formula products, rand() terms, chained |
| Session | 10 intervals x 50 RFQs, 500 sessions | 100 intervals x 50 RFQs, 100 sessions |
| Fair value | exchange prices, C = A + B | formula resolved to the 30 legs, rand at mean |
| PnL engine | trend book on A/B (drift in data) | gap arb on 170 formula products (no drift) |
| Volume / orders | quote through fair, v2 controller | same controller, edges in per-product vol units |
| Edge units | price x fixed scale | per-tick sd of the product's fair value |
| Customer types | informed ids detected from history | given: smart wider, dumb tighter |
| Hedging | every fill hedged to the book target | every fill hedged in product, gap-aware, limit-aware |
| Limits | 3 products, 50/100 | 200 products, 5-50, penalties up to 199: hedge band mandatory |
| Main risk | trend absent live -> PnL <= 0 | gaps smaller live / rivals arb too -> PnL rank; positive PnL still gates all points |

## Sim results (100 intervals, strong smart/dumb effect, rival side income 30,000/session)
Volume and orders rank 1 in all 20 cells. PnL rank 1 vs competitive/naive/sleepy fields, 5-8 vs fields that also buy volume at a loss (hogwar, volwar). Mean 1,836 / 2,000, worst cell 1,484, always eligible. Sim rival strengths are guesses.
