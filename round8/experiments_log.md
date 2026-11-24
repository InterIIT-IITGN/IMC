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

## E4 (2026-11-23/24): solo arena, 8 candidates (`solo_v1.json` vs `rivals_v1.json`, 50 seeds, each candidate alone)

Rivals: bhavay_r8, harsh_r8, akshit_r8, sayeed_r8 (stand-ins for strong teams) + mixed6 crowd. Results `round8/results/solo_v1/`.

| candidate | PnL vs bhavay_r8 (t) | worst | x fills | x notional | R7 points proxy |
|---|---:|---:|---:|---:|---:|
| B_ratio_gate (harsh gate x1.5 + close_late + pnl_first) | +19.4k (+4.7) | 105k | 0.84 | 0.73 | 2,897 |
| B_combo | +13.1k (+2.9) | 81k | 0.81 | 0.73 | 2,814 |
| B_close_pnl | +12.8k (+3.0) | 79k | 0.88 | 0.73 | 2,897 |
| H_soft_close | +3.2k (+0.7) | 98k | 0.95 | 0.96 | 2,921 |
| H_soft | +3.1k (+0.7) | 97k | 0.94 | 0.96 | 2,921 |
| B_close_small | +2.5k (+0.6) | 74k | 0.93 | 0.96 | 2,921 |
| harsh_r8 | -10.9k (-2.4) | 98k | 1.05 | 1.04 | 3,008 |
| bhavay_r8 (anchor, 195.8k) | | 68k | 3,318 | 13.8M | 3,008 |

The PnL gains come mostly from the smaller flow budget, which costs 27 % of notional: on the R7 table +7-10 % PnL buys no PnL
rank but loses volume rank, so the proxy rates them below the anchor. Aim: more PnL at the full flow budget. The ratio gate
at 1.5 adds ~+6.7k on top of close + pnl_first (B_ratio_gate vs B_close_pnl).

## E5 (2026-11-24): gate strength and flow budget at late close (`solo_v2.json`, same 50 seeds as E4; deterministic: repeated candidates identical)

| candidate (harsh base, end_intervals 6, book_stop 3) | PnL vs bhavay_r8 (t) | x fills | x notional |
|---|---:|---:|---:|
| gate 1.5, loss_frac 0.15 (B_ratio_gate) | +19.4k (+4.7) | 0.84 | 0.73 |
| gate 1.5, loss_frac 0.25 | +8.2k (+1.9) | 0.94 | 0.93 |
| gate 1.5, default flow (0.35) | +1.1k (+0.3) | 0.98 | 0.99 |
| gate 2.0, default flow | -3.3k (-0.7) | 0.99 | 0.99 |
| gate 1.5, loss_frac 0.5, boost 30 | -4.7k (-1.1) | 1.01 | 1.07 |

At the full flow budget the levers give nothing: the family sits on a PnL-vs-flow frontier and these parameters only slide
along it (R7-table proxy 2,900-3,100 for all, within noise). Moving the frontier needs better execution (impact 446k is the
largest cost against 756k inventory gain) or real-time speed. Next: E6, real-time 23-bot backtester with four frontier points.

## E6 (2026-11-24): first real-time 23-bot backtest (`round8/fields/bt_v1.json`, 4 sessions) -- INVALID regime, re-run as E7

Field: bhavay, harsh, ratio_pnl, ratio_flow, akshit, sayeed, kalp_r6set + 6 crowd (kalp_r8_core, mixed6) + 10 impact_dealer.
Mean PnL: kalp_r6set 134k, crowd 60-131k, akshit 69k (1st on points: 94M notional), harsh 40k, ratio_pnl 39k, ratio_flow 17k,
bhavay 15k. Latency 200-1,600 ms, ~1,600 late (stale) rejects per bot per session, tick lateness p99 519 ms.
Cause, found by profiling the exchange (`--profile-exchange`): the kit's demo ReplayPrices re-prices all 300 products from every
impact after each trade; the exchange sat at 98-99 % of a core all session. The live price model re-prices incrementally (the
engine's `reprice` path). Fixed with `round8/backtest/fast_prices.py` (bit-identical, tested). These results are NOT the live
regime; E7 repeats the test with the fast model.

## E7 (2026-11-24): real-time 23-bot backtest with the fast price model (`bt_v1.json`, 4 sessions, same seeds as E6)

| bot | mean PnL (se) | notional | orders | PS points | P(1st) | first to exchange | lag p50 |
|---|---:|---:|---:|---:|---:|---:|---:|
| akshit | 103.3k (24k) | 79.8M | 22,865 | 4,584 | 0.53 | | |
| bhavay | 105.6k (34k) | 68.8M | 19,523 | 4,376 | 0.18 | 8.9 % | 257 ms |
| harsh | 101.7k (36k) | 71.7M | 18,691 | 3,975 | 0.29 | 9.6 % | 247 ms |
| ratio_pnl | 112.6k (41k) | 48.5M | 14,142 | 3,568 | 0 | 6.6 % | 256 ms |
| ratio_flow | 88.2k (28k) | 73.5M | 17,157 | 3,280 | 0 | 9.3 % | 252 ms |
| kalp_r6set | 41.0k (40k) | 28.0M | 7,518 | 1,635 | 0 | 16.1 % | 184 ms |
| sayeed | 2.1k (45k) | 39.0M | 8,364 | 1,311 | 0 | 20.2 % | 166 ms |

Health: our reaction p50 ~77 ms (p99 ~540), tick lateness p50 32 ms, CPU 4.6 of 6 busy, throttled ~50 % of periods.
E6's reversal was the overloaded demo exchange: the ranking is back near the fast sim's. The R7 family ties on PnL; Akshit wins
on flow (+16 % notional, +17 % orders vs bhavay at equal PnL). Hypothesis: Akshit has no rebook, so the book uses less limit
room and more is left for customer fills (quotes are counted against limits as if they all fill). Test: E8.
