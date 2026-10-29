# Round 3 experiments log

Every idea tried, good or bad, with the numbers. Newest sections at the bottom. "Synth" runs are `round3/sim/run.py` with
solo sessions (each bot alone against the field, same seeds), field `mixed`, tuning seeds 1000+; report seeds 5000+ and the
replay windows were not used for tuning. PnL per session; se = standard error of the mean over sessions.

## 2026-10-27: history analysis (real data, `round3/analysis/`)

### Informed flow as a drift signal (`signal.py`)
Pooled net signed RFQ count of FK5S, H3VN, MR8Y per factor (A: A and C RFQs, B: B and C RFQs) vs the later factor move,
per-interval regression, Newey-West t:

| set | h=10 | h=30 | h=50 | h=100 | h=150 |
| --- | ---: | ---: | ---: | ---: | ---: |
| fitted 3 | +1.9 | +2.8 | +3.3 | +3.4 | +4.1 |
| all 12 | -0.4 | +0.6 | +0.6 | +1.7 | +2.6 |
| other 9 | -1.6 | -1.1 | -1.4 | +0.1 | +0.8 |

- Cross-validated selection (choose ids with t > 1 or 1.5 on one half, test the pooled signal on the other half): test t
  +0.9 to +2.2. The signal survives out of sample but is weaker than the in-sample t. Selection is consistent: FK5S and H3VN
  are chosen from either half; MR8Y from the second half only.
- Flow vs the PAST move (does the informed side follow a visible trend?): t -0.6, -0.1, -0.1, +1.3 at 10/30/50/100 ticks.
  The flow leads the price and does not follow it. That is what a price-impact mechanism produces ("after they ask, the
  price moves their way"), not a customer who knows the drift.
- Joint regression of the next-10-tick factor move on momentum (EWMA hl 20 / tick sd) and flow (EWMA 0.9 per interval):
  momentum t +6.0 to +6.8; fitted-3 flow t +2.0 to +2.2, coefficient ratio flow/momentum = 0.016 per RFQ count;
  all-12 flow t +0.8 to +1.2.

### Trend following (`momentum.py`): the main finding
A and B have persistent drift (variance ratio ~3 at 100 ticks). Hold clip(k x EWMA(log tick moves) / tick sd, +-100) of A
and B (+-50 at the end), state reset every session window (a live Dealer starts fresh each session), fee 0.01:

| hl (ticks) | k | history mean / sd / t | synth mean / sd |
| ---: | ---: | --- | --- |
| 10 | 100 | +129 / 170 / +5.7 | +124 / 198 |
| 10 | 1000 | +412 / 447 / +6.9 | +380 / 530 |
| 20 | 1000 | +453 / 451 / +7.6 | +411 / 516 |
| 40 | 1000 | +429 / 438 / +7.4 | +392 / 477 |

(History: 58 half-overlapping windows, so the t is overstated by about 1.4x; still about +5.) Both halves of the history
are positive. **The synthetic price model reproduces the history's momentum PnL (mean and sd) at every half-life**, so the
sim is fit for tuning this. Random-walk stress (`drift_mult` 0): mean -0.1, i.e. the edge is entirely the drift.

The PnL from the trend (+400 per session) is about 40x what quoting earns (+10 per session hedged, 220 fills). It decides
the PnL ranking.

## 2026-10-27: simulator changes

1. **Impact mode for informed customers** (`RosterCustomers(mode="impact")`, scenarios `impact`, `impact_hi`,
   `impact_other`, `impact_many`). The old (look-ahead) model makes the informed side follow the future move; on a
   history-sized sample it shows a flow-vs-past-move t of +1.2 (history 0.0). In impact mode the informed customers flip a
   coin and push the drift: each informed RFQ adds side x 0.022 x tick sd to the drift of each factor it touches, with 77% of
   the drift variance exogenous. Calibration (`calib_flow.py`, 12 replications of a 29-session sample, mean (sd)):

   | | lead t (h=50) | lag t (past 30) | joint t | VR100 |
   | --- | ---: | ---: | ---: | ---: |
   | history | +4.4 | +0.0 | +2.4 | 2.86 |
   | lookahead acc 0.58 | +2.9 (1.0) | +1.2 (1.1) | +3.3 (0.9) | 3.37 |
   | impact 0.022, share 0.77 | +2.7 (0.9) | +0.1 (0.8) | +3.8 (1.1) | 3.07 |
   | impact 0.03, share 0.6 | +3.5 (1.0) | +0.1 (0.7) | +5.4 (1.1) | 2.89 |

   Neither mode matches all three at once (the history's lead t is high and its joint t low; both within ~1.5 sd of the
   sample noise); impact gets the lag right. Prices are now built lazily (`LazyPath`) so customers can push them; with no
   impulses the paths are identical to the old generator (all tests unchanged).
2. **`run.py` runs each bot alone by default.** The old runner put all compared bots in one session, so variants of the same
   bot split the RFQs (4 near-identical bots: 58 fills each instead of ~220). `--shared` restores it. Added `--drift-mult`
   and `--field-mult`.
3. **Trend-following rivals** (`RivalDealer(trend_hl=, trend_book=)`) and a `trend` population in `points.py` (13 of 39
   rivals run a momentum book of 25-100 units), to test the PnL ranking when other teams find the drift too.

## 2026-10-27: kalp_r3_v1 (trend book + tight quotes + hedge fills to the book)

Design: target factor exposure X_A = A + C, X_B = B + C = clip(book x forecast / sat), forecast = momentum z + flow_w x
informed flow; every tick the A/B book is traded to target minus C; C is priced at A + B and traded on the exchange only to
stay inside its cap (40 during, 25 at the end) or when the gap is beyond arb_thr. Quotes: fair (formula) + 0.3 x EWMA drift
(one tick of drift risk until the hedge), +-0.01 x product vol scale, C skewed by its inventory.

### Momentum parameters (impact / clean, 300 sessions)
| variant | impact | clean |
| --- | ---: | ---: |
| hl 10, sat 0.05 / 0.15 / 0.3 | 362 / 343 / 286 | 368 / 350 / 295 |
| hl 20, sat 0.05 / 0.15 / 0.3 | 394 / 355 / 279 | 391 / 350 / 277 |
| hl 40, sat 0.05 / 0.15 / 0.3 | 384 / 326 / 234 | 363 / 305 / 217 |
| hl 15 / 25 / 30, sat 0.05 | 385 / 394 / 391 | 386 / 387 / 380 |
| hl 20, sat 0.02 | 398 | 398 |

A near-full book is best (sat 0.02-0.05); hl 20-25 flat. Chosen hl 20, sat 0.05.

Quote drift shift drift_beta 0 / 0.25 / 0.5 / 1.0: 379 / 393 / 394 / 381 (impact), 378 / 392 / 398 / 380 (clean). Chosen 0.3.

### Flow weight (300 sessions; fw = forecast weight per informed RFQ at 20 RFQs per interval)
| scenario | fw 0 | 0.008 | 0.016 | 0.03 |
| --- | ---: | ---: | ---: | ---: |
| fit (lookahead 0.58) | 413 | 462 | 481 | 489 |
| weak (0.54) | 415 | 434 | 436 | 422 |
| other (wrong ids) | 410 | 403 | 385 | 342 |
| impact | 374 | 388 | 394 | 391 |
| impact_hi | 421 | 447 | 463 | 477 |
| impact_other (wrong ids) | 357 | 345 | 327 | 287 |
| clean (nobody informed) | 416 | 409 | 392 | 349 |

Chosen 0.01: gains +14 to +55 when the ids are right, costs 7 to 15 when they are wrong.

### Online detection (per-customer markout t-stat learned in the session)
| variant | fit | other | impact | impact_other | clean | many |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| hard-coded ids (fw 0.01) | 468 | 400 | 390 | 341 | 406 | 486 |
| no flow | 413 | 410 | 374 | 357 | 416 | 405 |
| online only (k 0.5, no prior) | 410 | 420 | 371 | 352 | 411 | 415 |
| hard-coded + online 0.5 | 462 | 403 | 386 | 338 | 400 | 493 |
| online only (k 1.0) | 395 | 412 | 360 | 345 | 399 | 411 |

**Online detection is worth nothing**: inside one session each id sends ~40 RFQs, too few to see a 54-58% hit rate, and the
Dealer is rebuilt every session so nothing accumulates. Dropped. Hard-coded ids it is.

### Informed customers: decline, wide, or tight? (quoting only: momentum and flow off, 300 sessions)
| treatment | fit | strong (0.70) | impact | clean | fills |
| --- | ---: | ---: | ---: | ---: | ---: |
| tight to all, fills hedged | +10.4 | +8.0 | +11.9 | +13.1 | 223 |
| informed +0.1 wider, hedged | +12.0 | +11.9 | +11.7 | +12.0 | 169 |
| informed declined, hedged | +11.7 | +11.7 | +11.2 | +11.4 | 167 |
| tight to all, held (no hedge) | -42.6 | -154.7 | +6.2 | +46.4 | 228 |
| informed +0.3, held | +28.6 | +29.4 | +16.3 | +28.4 | 170 |
| informed declined, held | +28.5 | +29.4 | +16.3 | +28.4 | 170 |

When fills are hedged at once, informed flow costs 1.5-4 per session for ~55 more fills (+33% orders); a fill only carries
one tick of drift. Unhedged, informed flow is ruinous at high accuracy (-155 at 0.70). Answer: quote them tight, hedge
the fill, and use their flow as a forecast.

Break-even edge for HOLDING an informed fill to horizon H (look-ahead model): (2a - 1) x E|fair move over H|. For A
(tick sd 0.318, VR(100) ~3): E|move| ~4.4 at H = 100 and ~2.0 at H = 30, so at a = 0.58 the break-even edge is ~0.70 per
unit (H 100) or ~0.31 (H 30); at a = 0.54, ~0.35 / ~0.16. Any realistic quote edge (0.01-0.10) is far below that. Hedged
after one tick the cost is ~(2a - 1) x E|move| / H + fee ~ 0.007 + 0.01 per unit, below a 0.02 edge. In impact mode an informed
RFQ moves the price by ~0.007 per tick for A, so the one-tick cost is the same order.

### Gap arb, C skew, band (impact / fit, 300 sessions)
| variant | impact | fit |
| --- | ---: | ---: |
| arb 0.08 x 20, c_skew 0.002 (v1) | 390 | 468 |
| no arb | 394 | 471 |
| arb 0.05 | 388 | 466 |
| arb 0.12 | 393 | 471 |
| arb size 35 | 378 | 455 |
| c_skew 0 | 372 | 445 |
| c_skew 0.004 / 0.008 | 387 / 351 | 466 / 431 |
| band 1 / 10 | 390 / 389 | 468 / 467 |

The arb is worth nothing measurable here (C quoted off A + B already harvests the gap from customers, and arb units use the
C limit). Kept at 0.12 x 20 (locked-in value at 1.2 sd gaps). The C skew matters (+17 to +23 vs none); 0.002 is best.

### Confirmation on the report seeds (5000+, 300 sessions; fw 0.01, arb 0.12, edge +0.01)
All 11 customer scenarios x fields mixed / aware / tight: mean +337 to +516 per session (min: impact_other in the tight field).
Flow vs no flow on the same seeds: +60 (fit), +30 (weak), +138 (strong), +88 (many), +59 (short), +31 (impact), +50
(impact_hi); -4 (clean), -4 (other), -9 (impact_other). Losing sessions 10-24%; the sd per session is ~450.

## 2026-10-27: quoting for points (`points.py`, 40 teams, 3 rounds x 50 sessions)

### Edge sweep (customers fit, seeds 2000+): points (max 2000)
| edge | naive | competitive | aware | sleepy | hogwar | trend |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| +0.03 | 1690 | 1792 | 1901 | 1901 | 1199 | 1235 |
| +0.01 | 1831 | 1869 | 1901 | 1901 | 1378 | 1313 |
| +0.01, informed +0.1 | 1802 | 1870 | 1901 | 1901 | 1378 | 1264 |
| 0.00 | 1862 | 1901 | 1901 | 1901 | 1646 | 1396 |
| -0.03 | 1901 | 1901 | 1901 | 1901 | 1901 | 1776 |
| -0.06 | 1901 | 1901 | 1901 | 1901 | 1901 | 1901 |

PnL rank is 1 in every cell (the rivals' best PnL is far below the trend book's); the edge only moves the volume and orders
ranks. Quoting the informed ids wider loses points (fewer orders) and gains nothing (fills are hedged).

### Clearing-price learner: failed
Quote edge = 30th/50th percentile of the winning edges of RFQs we lost, minus a tick, floored. It never left the floor: we
only see the winning price of RFQs we lost, and at the floor those are the loss-leaders' (30th percentile -0.04 to -0.11).
The censoring makes the learner push tighter, never wider. Identical results to a fixed edge at the floor. Dropped.

### Cost of the aggressive edge (synth report seeds, 200-300 sessions, field mixed)
| edge | impact | fit | clean | replay mixed | replay tight |
| --- | ---: | ---: | ---: | ---: | ---: |
| +0.01 | 390 | 446 | 384 | 442 | 427 |
| -0.015 | | | | 423 | 410 |
| -0.03 | | | | 408 | 399 |
| -0.05 | 289 | 348 | 278 | 386 | 380 |

At 50 RFQs per interval, -0.05 costs ~95 per session (edge vs fair -93; 409 fills, 2190 units instead of 223 / 1190).

### Final: edge -0.05 (report seeds 7000+, 3 rounds x 50 sessions), points (min over rounds in brackets)
| population | fit | impact | other (wrong ids) | edge +0.01, fit |
| --- | --- | --- | --- | --- |
| naive | 1901 (1901) | 1901 (1901) | 1901 (1901) | 1830 (1806) |
| competitive | 1901 (1901) | 1901 (1901) | 1901 (1901) | 1901 (1901) |
| aware | 1901 (1901) | 1901 (1901) | 1901 (1901) | 1901 (1901) |
| sleepy | 1901 (1901) | 1901 (1901) | 1901 (1901) | 1901 (1901) |
| hogwar | 1901 (1901) | 1901 (1901) | 1901 (1901) | 1672 (1601) |
| trend | 1885 (1877) | 1901 (1901) | 1885 (1853) | 1375 (1326) |

Eligible in 100% of rounds everywhere; average PnL 262-470 per session. 1901 = rank 1 in all three rankings.

### Stress: no exogenous drift (`--drift-mult 0`, report seeds, 300 sessions)
| variant | impact / mixed | fit / mixed | impact / tight | fit / tight |
| --- | ---: | ---: | ---: | ---: |
| edge +0.01 | +120 | +51 | +107 | +37 |
| edge -0.03 | +53 | -14 | +42 | -27 |
| edge -0.06 | -13 | -79 | -27 | -92 |
| quoting only (+0.01, no book) | +2 | 0 | -7 | -12 |

With customers pushing prices (impact) or informed flow (fit) some trend survives, but the aggressive edge is then no longer
paid for: **if the live prices have no trend, the final bot is likely ineligible.** With half the drift (`drift_mult` 0.5)
edge -0.03 still makes +92 to +130. The history rejects the no-drift world strongly (momentum t ~ +5 to +7 on real data, both
halves), and the organisers say the live sessions come from the same model as the history.

## Live check
`python r3/r3_demo.py --bot round3/final_submission/3089_round3.py --check-only`: passed (6 warnings, all about quotes through
the market: intended). A full websocket demo session with v1 (edge +0.01): +402, 179 orders, 0 rejects, 0 penalties.
The final adds a guard for skipped price updates (the live runner drops stale updates when the bot falls behind: the EWMA now
decays over the whole price-version gap).

## 2026-10-28: the volume strategy ("smaller profits, more volume")

### What Round 1 says (`round1/analysis/r1_points.py`, `round1/POSTMORTEM.md`)
The five volume teams scored 75-100 points (we scored 44.8), but the winner (141.5) won on PnL rank 1 with moderate volume.
Volume only counts for teams with positive average PnL, and the volume teams stayed eligible only because the exchange arb
(+13/session) paid for their customer losses (-5 to -9). They paid a roughly fixed bonus per ORDER: winning edge -0.14 per
unit at size 2, -0.06 at size 10 (A tick sd 0.34 in R1 vs 0.32 in R3, so the numbers transfer). In R3 (500 RFQs per session)
that bonus on most RFQs costs ~200 per session: only a team with a big PnL source (the trend book) can pay it and stay eligible.

### Sim additions
- `RivalDealer(order_bonus=)`: per-unit edge -= bonus / size (the R1 pattern).
- Populations `volwar` (12 eligible volume teams, bonus 0.05-0.4 per order, half with trend books) and `volwar_hard` (bonus
  0.1-0.8, every volume team with a strong trend book; the best one makes ~330 per session).
- `points.py` prints the best ELIGIBLE rival's PnL, notional and orders, and full bot labels.
- `round3/analysis/volume_cost.py`: PnL, orders and notional won per quoting structure.

### Cost of volume (solo vs the crowd field, impact customers, 150 sessions, field mixed)
| quoting | PnL | orders (of 500) | cost per order |
| --- | ---: | ---: | ---: |
| edge +0.01 | 402 | 225 | -0.03 |
| -0.03 | 334 | 371 | 0.14 |
| -0.05 | 289 | 410 | 0.23 |
| -0.08 | 213 | 452 | 0.38 |
| -0.12 | 106 | 486 | 0.57 |
| -0.02 per unit, -0.1 per order | 312 | 408 | 0.18 |
Steeply diminishing returns; a per-order bonus buys orders ~20% cheaper than a flat per-unit edge (cheap on size-2 RFQs).
Against a single crowd that loses everything we don't win, a fixed -0.05/-0.3 setting gives away ~250 per session and goes
negative at half the drift.

### Points (impact customers, report seeds 8000+, 3 rounds x 50 sessions)
| population | fixed -0.05 (submitted) | fixed -0.08 / -0.1 per order | fixed -0.05 / -0.3 per order | v2 adaptive, default (margin 0.15, cap -0.08 / -0.4) | **v2, margin 0.05, cap -0.06 / -0.3** |
| --- | ---: | ---: | ---: | ---: | ---: |
| naive | 1901 | 1901 | 1901 | 1901 | 1901 (PnL 280) |
| competitive | 1901 | 1901 | 1901 | 1901 | 1901 (368) |
| aware | 1901 | 1901 | 1901 | 1901 | 1901 (367) |
| sleepy | 1901 | 1901 | 1901 | 1901 | 1901 (353) |
| hogwar | 1901 | 1901 | 1901 | 1901 | 1901 (337) |
| trend | 1869 | 1885 | 1854 | 1901 | 1901 (344) |
| volwar | 1901 | 1869 | 1838 | 1869 | 1885 (288) |
| volwar_hard | **1807** | 1901 | 1901 | 1870 | 1877 (380) |
| mean / worst | 1886 / 1807 | 1895 / 1869 | 1887 / 1838 | 1893 / 1869 | **1896 / 1877** |

Earlier sweep (seeds 3000, volwar_hard): flat -0.03 1611, -0.05 1807, -0.08 1885, -0.12 1823 (loses PnL rank to the volume
teams' trend books). Paying more for flow backfires once the volume teams have trend books: PnL rank is worth twice volume or
orders. Variant tuning of v2 (margin 0.05 vs 0.15; rival budget 100 vs 150; cap) on volwar / trend / volwar_hard / naive:
margin 0.05 1901 / 1901 / 1870 / 1901; + cap -0.06/-0.3 1885 / 1901 / 1877 / 1901; budget 100 1869 / 1901 / 1870 / 1901.

### kalp_r3_v2: adaptive volume controller
Every customer result names the winner, so v2 counts its own orders and notional and the best single rival's during the
session. Aggressiveness level in [0, 1]: per-unit edge 0.01 -> -0.06 (x vol scale), per-order bonus 0 -> -0.3 / size. After
every match: behind on orders or notional (ratio < 1.05) -> level +0.1; ahead by > 15% -> level -0.1. Rivals whose customer
giveaway (winning price vs our fair) exceeds 150 per session pro rata are treated as ineligible and ignored. Result: rank 1 in
all three rankings in 6 of 8 populations, never below 1877, while keeping PnL high where the field is soft (353 in sleepy vs
153 for fixed -0.08 / -0.1). Live demo session (seed 11, row 1500): +285, 188 orders, markup -26, 0 rejects, 0 penalties
(the submitted bot: +248, 194 orders, markup -54).

Not verified: the `fit` customer model for these runs (stopped to save time; it never changed a ranking before); the 150
rival budget is a judgment; the volume populations are my calibration of the real field.

## 2026-10-29: kalp vs sayeed, and the merge (`round3/strategies/merged_r3.py`)

Both bots share the trend book and hedging; they differ only in quoting. Head-to-head (alone vs 39 rivals, 2 rounds x 40 sessions,
seeds 21000+): identical 1901 in naive / competitive / aware / sleepy / hogwar / trend; **volwar_hard: 3089 1877, sayeed 1572**
(fixed edges cannot escalate: volume rank 8). Sayeed earns more PnL where the field is soft (+20 to +90) and 8-16 more on replay
(403 vs 388-419 depending on seeds). No drift (`--drift-mult 0`): both about equally bad (-50 to -120 tight field, clean customers);
the guard is weak. Noise: se ~30 per 150 sessions, so only paired differences mean anything.

Merge = 3089 v2 controller + Sayeed's PnL guard on the aggression level (level capped at g(session PnL): g0 at start, 1 at +60,
falling to 0 at -140) + optional size scaling of the per-unit edge.
- Guard g0 0.7 / 0.5 (paired, 120 sessions): +8 to +15 PnL at no drift, +3 to +9 with drift, +30 to +40 in soft-field points runs.
  g0 0.85 / guard_full 30 are indistinguishable from 0.7. Cost: volwar_hard 1877 -> 1871 (orders rank 2 either way).
- Size scaling (size 10 edge x0.5): +3 PnL, but volwar_hard falls to 1822. Dropped (option left, default off).
- Final (seeds 31000+, 3 rounds x 40, all 8 populations): merged 1898 mean / 1877 worst / PnL 418; 3089 1898 / 1877 / 404;
  sayeed 1858 / 1551 / 442. Replay: merged 422 / 413 (mixed / tight), 3089 419 / 408, sayeed 403 / 396.
- Verdict: merged_r3 is a small, safe improvement over 3089 (same points, +14 PnL, ~+10 at no drift), not a step change.
  Not fixed: with no live trend, every variant is still ineligible. Pre-flight passes.

### 2026-10-29 (later): tuning the merge, branch `r3_merged`
Defaults now g0 0.7 (guard) and order_hi -0.45 (per-order cap was -0.3). Sweeps (volwar_hard / volwar / trend, 4 rounds x 40, seeds 41000+):
- Guard shape (guard_lo -60, g0 0.5, floor 0.2): no change in points, no-drift PnL -35 to -39 vs -39 (nothing gained).
- level0 0.8 / step 0.2: volwar_hard 1877 (vs 1871), no-drift -53.
- order_hi -0.45 + edge_hi -0.07: volwar_hard 1901, but PnL -14 per session in every population and no-drift -51 (vs -39).
- order_hi -0.45 with edge_hi kept at -0.06: 1893 over 6 rounds (vs 1873 at -0.38/-0.065). **Adopted.**
Final vs 3089_round3 (seeds 46000/47000): points identical 1901 in 7 populations, volwar_hard 1893 vs 1877; PnL per session
348 vs 354 (drift 1), 127 vs 130 (drift 0.5), 7.5 vs 7.9 (drift 0, mean of 6 cells); replay 419/409 vs 419/408. Pre-flight passes.
So: +16 points in one extreme population for -3 to -6 PnL. The no-trend problem is unchanged (still ineligible at drift 0 in the
clean/tight cells). Candidate file: `round3/final_submission/3089_round3_merged.py` (the submitted 3089_round3.py is untouched).

## 2026-10-29: ace_r3 = merged_r3 + C as extra trend exposure (`round3/strategies/ace_r3.py`)

**Finding: the trend book left a third of its capacity unused.** Each factor was capped at the A/B interval limit (100), but C has its
own interval limit (50) and one unit of C carries both A and B exposure (one 0.02 fee). When the A and B trend signals agree
(~half the time) hold C = +-50 on top of A = B = +-100: factor exposure 150 each. At the close the existing logic already used
C (75 per factor); during the session it did not. New params: `c_book` (50), `c_band` (8). C quotes skew against `c - c_goal`
so the deliberate C book is not unwound by the quote skew. Closing and gap-arb logic unchanged.
- Synth, field mixed, 150 sessions, paired: fit 428 -> 558 (c_book 50; 25: 504, 40: 537), impact 355 -> 478, clean 360 -> 461.
- **Real-history replay** (100 windows): mixed 418 -> 560, tight 409 -> 557. Sd rises ~40% (414 -> 593); losing sessions unchanged (14-17%).
- Half drift: 171 -> 230 (fit), 87 -> 120 (clean). No drift: +58 -> +79 (fit), -12 -> -7 (clean); never worse. 0 penalties.
- Points (8 populations, 3 x 40, seeds 53000+): 1901 in every population, incl. volwar_hard (merged: 1901 on these seeds);
  avg PnL ace 497-587 vs merged 337-449; best eligible rival PnL 280-394 (trend / volwar / volwar_hard).
- Live demo (organisers' exchange, 10 intervals, 50 RFQs): seed 11 row 1500 +538, seed 5 row 300 +1239; 0 rejects, 0 penalties,
  end positions inside the settlement limits. Pre-flight passes.

Tried and dropped in the same session:
- Forecast kernel (history 580 windows, synth 600; sign-follow score): ewma5 6.9 | ewma10 8.4 | ewma20 8.6 | ewma30 8.9 | ewma50 9.2 |
  expanding mean 9.3 | Kalman OU (rho .99/.995) 9.0/9.4 vs synth 9.3/9.2. All within noise (se ~0.5): the kernel is not where gains are.
- C - (A + B) gap as a predictor of A / B moves: raw t of +-3 to 5 comes from overlapping windows (about 1 independent); dropped.
- Not changed: per-ranking (orders vs notional) split controller, because the sim is saturated at 1901 and cannot show it.
Candidate file: `round3/final_submission/3089_round3_ace.py` (3089_round3.py and the earlier merged candidate are untouched).

## 2026-10-29: fine tuning and out-of-sample comparison -> `ace_r3_final` (`round3/final_submission/3089_round3_final.py`)

Method: one-parameter sweeps on tuning seeds 60000-66000 (200 sessions x 4 customer models fit/impact/clean/other x fields mixed,tight, so
8 cells, paired with the base), then combinations on new seeds, then a confirmation on untouched seeds (80000+, 81000, 82000) and replay.
`run.py` plays one passive crowd as rival, so only trend-side parameters can be tuned on PnL; quoting-controller parameters were
checked on points against volwar_hard / volwar / trend / hogwar / naive / competitive (4 x 40, seeds 63000).

Sweep results (change vs ace_r3 default, mean over 8 cells): flow_w 0 -34, 0.005 -13, 0.02 +9; mom_sat 0.02 +5.5, 0.1 -27; g0 0.5 +2,
1.0 -12; c_skew 0 -6, 0.004 +2; drift_beta 0 / 0.6 -4.5; band 2 / 8 0; mom_hl 15 -5, 30 -2, 45 -8 (later, on the tuned base, 25 +4/+13);
c_book 40 -20 (50 stays). Guard shape (guard_full 30/120, guard_lo -80/-250, floor 0.2): 0 to -9, left as is; g0 0.3 +3.
Quoting controller on points (volwar_hard / volwar / trend / hogwar / naive / competitive): default 1889/1901x5; level0 0.2, step 0.2,
edge_lo 0.03, edge_hi -0.04, order_hi -0.3 all within 1860-1889 on volwar_hard (noise ~10) with PnL +/-20: **defaults kept**.
Combined trend tuning (seeds 64000-66000): {flow_w .015, mom_sat .03, c_skew .003, g0 .5} +18 (ace_tuned); then {flow_w .02, mom_sat .02,
mom_hl 25, g0 .3} +9 / +25 / +36 at drift 1 / 0.5 / 0 (FINAL). Each piece alone is smaller (+7 to +20), so the gain is from the combination.

**Out-of-sample confirmation** (seeds 80000+, 150 sessions x 6 customer models fit/impact/clean/other/strong/many x fields mixed,tight,aware;
mean PnL per session over the 18 cells, worst cell, losing sessions):

| bot | drift 1 | drift 0.5 | drift 0 | replay (real history) |
| --- | ---: | ---: | ---: | ---: |
| 3089_round3 (submitted) | 341 (min 285) 23.8% | 106 (31) 40% | +6 (-84) 49% | 413 |
| sayeed_r3_mm | 304 (252) | 87 (19) | -4 (-85) | 400 |
| merged_r3 | 339 (288) | 108 (34) | +9 (-76) | 414 |
| ace_r3_tuned | 490 (373) 22.8% | 172 (30) 37% | +47 (-111) 47% | 572 |
| **ace_r3_final** | **514 (359) 21.6%** | **203 (29) 35%** | **+93 (-98) 43%** | **592** |

Points (40 teams, all 8 populations, 3 x 40 sessions, two untouched seed sets 81000 / 82000; mean / worst population / avg PnL):
3089 1898 / 1877 / 326 and 1896 / 1830 / 455; sayeed 1855 / 1532 and 1857 / 1551 (collapses in volwar_hard, 1565-1578);
merged 1899 / 1877 and 1899 / 1853; ace_tuned 1900 / 1877 / 482 and 1901 / 1901 / 642;
**FINAL 1900 / 1877 / 518 and 1901 / 1901 / 669.** FINAL loses nothing against anyone in any population and has ~1.6x the PnL of 3089.
Pre-flight passes (6 warnings: quotes through the market, intended); test_sim.py passes; three live demo sessions (seeds 11/5/23):
+831, +1296, +2237 with 0 rejects, 0 penalties, end positions inside the settlement limits.

Caveats: the rival field, informed-customer model and drift are our calibration; with zero drift FINAL is still negative in the worst
cells (-98), so a no-trend world could still cost eligibility, although the average is now positive. The PnL gain is ~+50% over 3089
from the C-book plus tuning; points cannot show it because rank 1 saturates at 1901 in the sim.

## 2026-10-29: harsh_r3_v1, branch r3_harsh

Training-only history analysis plus 15,690 generated development candidate-sessions;
new strategy uses the C directional limit as well as A/B, causal trend/flow forecasts,
and budgeted order/notional subsidies with learned winning prices. Selected defaults:
half-life 35, saturation .025, flow .02, order subsidy .8, notional subsidy .08,
initial aggression .8, step .2, formula-marked funding guard .7 -> 1 at PnL 80.

Frozen-source validation: 500 sessions/cell, 10 intervals, 50 RFQs/interval, exactly
22 rivals. Independent price/RFQ seeds 90000000-90000499 and fresh field seed 73.
First-place-full scoring, 1000/500/500 weights, occupied-place tie averaging.

| Field | Harsh points | Sayeed default | Kalp v2 default | Harsh overall place |
| --- | ---: | ---: | ---: | ---: |
| peers / fitted | 1914.9 | 833.6 | 833.6 | 1/23 |
| arms / fitted | 1382.8 | 493.4 | 1224.0 | 3/23 |
| arms / impact | 1382.8 | 518.0 | 1303.4 | 3/23 |

Not a claim of a guaranteed win: same-capacity rivals lead PnL in the arms-race
fields. The final impact points advantage over Kalp has bootstrap 95% interval
[0,158.8]. No actual test datasets were read or used for tuning. The final source
was not modified after independent validation started.

4,800 additional frozen PnL stress candidate-sessions: Harsh beats both defaults
with weak drift, wrong customer IDs, fast drift changes and double volatility,
but loses with zero/reverting drift (-195.6 / -207.6 per session). The funding guard
does not guarantee eligibility. Preflight, 9 contract tests, 10 simulator checks,
and actual organiser runner demo passed; no penalties/rejects/stops in validation.

Complete analysis, all parameter/scenario manifests, seeds and compact evidence:
[harsh_r3_v1.md](explanations/harsh_r3_v1.md) and
[harsh_r3_evidence/](explanations/harsh_r3_evidence/).

## 2026-10-29: submission decision and cleanup
Decision (team): **submit Harsh's bot.** `final_submission/3089_round3.py` is now byte-identical to `strategies/harsh_r3_v1.py`
(sha256 fc83e8d1... in his notes; pre-flight passes). Kalp's v2 stays as `strategies/kalp_r3_v2.py`. The merged / ace / ace-final
candidates moved to `final_submission/candidates/` (the paths above refer to `final_submission/3089_round3_{merged,ace,final}.py`).
Cross-evaluation in Harsh's evaluator (6 bots x 9 scenarios, 200 sessions, field seeds 73 and 91; tables in `RUN_TABLES.md`):
mean points harsh 1368 / 1341, ace_r3_final 1334 / 1341, ace_r3_tuned 1288 / 1303, merged 1077 / 1104, 3089 (Kalp v2) 1059 / 1078,
sayeed 750 / 842. Harsh leads vs volume-chasing peers (1915 vs 1682: ace_final wins 2.8 fills/session there, its controller caps
are too small), ace leads in the arms race and loses less at zero drift. Raising ace's cap (order_hi -0.8) closed most of the gap
on tuning seeds (1753 vs harsh 1768) at ~85 PnL/session cost; `hybrid_r3.py` (ace core + Harsh-style quoting) landed at 1710-1763
on one tuning set and was not validated further. No further experiments were run.
