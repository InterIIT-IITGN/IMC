# Round 8 experiments log

Every idea tried, good or bad, with its numbers (same fields and seeds when comparing).

## E1 (2026-11-23): baseline arena, six R8 ports

`round8/analysis/arena8.py --mode synth --sessions 100` with `round8/fields/arena_v1.json`: 6 candidates and the mixed6 crowd
(`kalp_r8_core`) in one session, `war` x4 quote field, random order, 400 intervals, train-half fit and roster.
Results: `round8/results/arena_v1/synth.json`.

| bot | mean PnL | vs bhavay_r8 (t) | fills | notional | impact |
|---|---:|---:|---:|---:|---:|
| bhavay_r8 (R7 submitted) | 236.5k | | 4,202 | 17.2M | 405k |
| akshit_r8 | 223.4k | -13.2k (-3.6) | 3,845 | 16.3M | 373k |
| harsh_r8 | 207.9k | -28.6k (-7.8) | 4,636 | 18.7M | 198k |
| sayeed_r8 | 169.8k | -66.8k (-15.6) | 3,363 | 13.2M | 569k |
| kalp_r8_r6set | 54.9k | -181.6k (-29.6) | 722 | 3.4M | 544k |
| kalp_r8_r7set | 42.0k | -194.5k (-33.6) | 1,220 | 5.5M | 540k |

The R7 ranking holds in R8. The Kalp lineage pays as much impact as Bhavay for a quarter of the gain (crowd failure, as in
R7). PnL levels are ~7x R7's arena (more informed customers, horizon 6, more RFQs). Harsh pays half the impact of Bhavay for
88 % of its PnL and more flow.

## E2 (2026-11-23): one-lever variants of bhavay_r8 (`round8/fields/arena_v2.json`, 100 synth sessions, same seeds as E1)

Seven Bhavay copies share one signal in every session (clone crowding), so absolute PnL falls (bhavay_r8 107k vs 236k in E1);
the paired differences are what count. Points proxy = our R7 row scaled by the ratios to bhavay_r8, re-scored (PS rule).

| variant | PnL vs bhavay_r8 (t) | x fills | x notional | impact | R7 points proxy |
|---|---:|---:|---:|---:|---:|
| harsh_r8 (ratio gate) | -7.8k (-1.8) | 1.82 | 1.43 | 132k vs 501k | 3,497 (3rd); worst session +18k |
| book_small (book_gamma 2.2) | +1.0k (+0.4) | 1.47 | 1.43 | 447k | 3,396 (4th) |
| close_late (end_intervals 6, book_stop 3) | +7.2k (+2.2) | 1.02 | 1.01 | 497k | 3,164 |
| flow_more (loss_frac 0.5, boost 30) | -1.0k (-0.4) | 1.06 | 1.10 | 504k | 3,105 |
| pnl_first (loss_frac 0.15, bonuses 3) | +13.2k (+5.3) | 0.88 | 0.74 | 499k | 3,062 |
| book_big (book_gamma 1.0) | -35.3k (-8.9) | 1.44 | 1.13 | 544k | 2,883 |
| alpha_up (alpha_scale 1.25) | -28.9k (-8.6) | 1.04 | 0.87 | 639k | 2,505 |

Rejected: book_big, alpha_up. Kept for combination: ratio gate, book_gamma 2.2, close_late, and the flow budget both ways.

## E3 (2026-11-23): combinations, shared arena (`round8/fields/arena_v3.json`, 100 synth sessions)

| candidate | PnL vs bhavay_r8 (t) | x fills | impact |
|---|---:|---:|---:|
| B_combo (bhavay + close_late + book_gamma 2.2 + pnl_first) | +20.2k (+6.9) | 0.54 | 488k |
| H_soft (harsh, gate_scale 1.25) | +10.3k (+3.4) | 0.52 | 365k |
| H_close (harsh + close_late) | +6.4k (+2.0) | 0.46 | 275k |
| harsh_r8 | +5.9k (+1.6) | 0.46 | 273k |
| H_combo_pnl | -11.5k (-3.5) | 0.48 | 253k |
| H_small (harsh, book_gamma 2.2) | -23.7k (-6.9) | 0.56 | 255k |
| H_combo (harsh + close + small) | -29.4k (-8.2) | 0.59 | 248k |

Lesson: in a shared arena our variants are each other's main rivals, and the result depends on the mix. Here bhavay_r8
(cheapest flow among Harsh variants) took 3,870 fills, so every flow-based proxy favours it; in E2 the same harsh_r8 had 1.82x
bhavay's fills. book_gamma 2.2 helps Bhavay but hurts the Harsh family. Next: solo mode (each candidate alone against fixed
rivals, same seeds), E4.
