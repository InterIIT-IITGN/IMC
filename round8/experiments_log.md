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

## E9 (2026-11-24): defaults vs tuned, real time (`bt_v3.json`) -- STOPPED, superseded by E10

Started 12:27 by the pipeline; the first wave shared the machine with another user's 50-process job (load ~65 on 32 threads).
Stopped at ~13:15 (user's decision) before any session finished: all ten of its bots are in E10's field. E8 (`bt_v2.json`) not run.

## E10 (2026-11-24): final 23-candidate real-time test (`round8/fields/bt_final23.json`, 20 sessions, seeds 830000..)

Research (public IMC Prosperity write-ups, `round8/PROSPERITY_IDEAS.md`) gave one new mechanism for the R7 family:
`settle_trunc` (default off; bhavay / harsh / akshit / sayeed `_r8.py`): settlement is on the fair price ~1.4 intervals after the
last match, so a customer's 6-interval information only pays for the part of its horizon before settlement. With it on, the
expected move M (quotes) and M_now (book) of an RFQ from `a` intervals ago use min(h-1-a, left) / h instead of (h-1-a) / h.
Default off reproduces the old bots exactly (paired holdout session identical); on: -109 on one holdout session (it acts only
in the last ~6 intervals). Pre-flight passed for all four patched files.
Field = the 23 candidates only (no crowd, no impact dealers), every bot from its base file plus params:
the 5 defaults (bhavay, harsh, akshit, sayeed, kalp = kalp_r8_r6set), their tune8 "tuned" params (`_t`), for the R7 family
`_tr` (settle_trunc), `_ttr` (tuned + settle_trunc), `_trf` (settle_trunc + flow budget x0.7: the one change with PnL t ~ +3
for every bot in the tune8 sweep), and kalp7 (kalp_r8_r7set). Smoke test (12 intervals): all 23 connected, no errors / halts;
reaction p50 ~80 ms (akshit ~300-370 ms), CPU 4.0 of 6 busy, throttled 38 %.
STOPPED after 3 of 20 sessions (13:45, user's decision): EVERY bot lost money (mean PnL -31k to -223k; akshit family best
-31k to -51k, bhavay / harsh -58k to -86k, kalp -110k to -156k, sayeed default / _tr / _trf ~ -220k). 23 bots on the same
customer signal crowd the exchange alpha away (cf. R6: 10 clones -> everyone ~ 0); no bot eligible, so no points ranking.
settle_trunc and flow x0.7 within noise of their parents (se 10-30k). Akshit variants and sayeed_t/_ttr react in ~340 ms vs ~105 ms.

## E11 (2026-11-24): final test in a live-like field (`round8/fields/bt_final10.json`, 50 sessions, seeds 840000.., 4 at a time)

The 10 least crowding-hurt E10 candidates (akshit, akshit_t, akshit_tr, akshit_ttr, akshit_trf, sayeed_t, sayeed_ttr, harsh,
harsh_tr, bhavay) + the 6-bot crowd (kalp_r8_core, mixed6) + 7 impact dealers, the E7/E9 design; all paired on the same sessions.
Stopped at 32 of 50 sessions (user: enough). Full table `round8/results/bt_final10_report.md` (`round8/backtest/full_table.py`).
| bot | points (5-95 %) | P(1st) | PnL (se) | P(PnL>0) | orders | cust. notional | ex. trades | fees |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| harsh | 4,695 (3,795-4,695) | 0.50 | 81.5k (9.7k) | 0.97 | 3,407 | 12.82M | 78.7k | 58.3k |
| harsh_tr | 4,284 (3,514-4,695) | 0.40 | 80.9k (8.1k) | 0.97 | 3,349 | 12.55M | 78.7k | 58.2k |
| bhavay | 3,892 (3,339-4,483) | 0.07 | 78.5k (9.5k) | 0.97 | 3,277 | 12.25M | 79.6k | 60.7k |
| crowd3 (best crowd) | 3,464 | 0.02 | 71.9k (12.8k) | 0.81 | 4,584 | 10.72M | 41.3k | 26.0k |
| akshit_ttr (best akshit) | 2,594 | 0 | 69.9k (10.3k) | 0.94 | 2,828 | 10.81M | 33.3k | 42.8k |
| sayeed_ttr | 1,732 | 0 | 58.7k (10.3k) | 0.81 | 2,647 | 10.79M | 26.3k | 34.5k |
Paired (28 sessions): harsh_tr - harsh -1.7k (t -0.4); bhavay - harsh -6.8k (t -1.9); akshit_ttr - harsh -12.1k (t -2.3);
akshit_trf - akshit_tr +8.2k (t +1.7) but fewer fills. No penalties, breaches, halts, stops for any candidate.
"Reaction latency" (harsh 18 ms vs akshit 155 ms) is an artefact of trade count (harsh's rebook re-sends ~200 orders per
interval); at the interval open every bot is ~123 ms behind the first and first 5-6 % of the time (random broadcast order).
Profiling (round7/perf/record.py --round r8 + replay.py): on_market 0.52 (harsh) / 0.73 (akshit) / 0.64 ms (sayeed); speed is
not the gap, the rebook is (exchange units 683k vs 573k).

## E12 (2026-11-24): the new GitHub bots (`round8/fields/bt_e12.json`, 30 sessions, seeds 850000.., 5 at a time)

harsh_v1 = `round8/strategies/harsh_r8_v1.py` (branch harsh_r8, b832cc5: v3 + intra-interval trades vs the clean fair + live
message-rate guard), raj_v3 = `round8/strategies/raj_r8_v3.py` (branch raj_r8, 35440d4: final_submission/3089_round8.py = v2 +
rival-impact tracker + bridge), plus harsh, harsh_tr, bhavay from E11, the 6-bot crowd and 12 impact dealers. Both new bots
passed pre-flight; 12-interval smoke test clean (no stops, halts, late, rejects).
Done 22:22 (30/30 sessions). Full table `round8/results/bt_e12_full.md`.
| bot | points (5-95 %) | P(1st) | PnL (se) | P(PnL>0) | worst | orders | cust. notional | ex. trades | fees | first at open | react p50/p99 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| harsh_v1 | 4,787 (4,575-5,000) | 0.80 | 239.8k (13.2k) | 1.00 | 81.1k | 9,206 | 30.24M | 164.3k | 71.0k | 9.4 % | 28 / 389 ms |
| raj_v3 | 4,787 (4,575-5,000) | 0.20 | 232.4k (8.5k) | 1.00 | 136.1k | 9,682 | 30.57M | 51.4k | 47.3k | 7.8 % | 126 / 698 ms |
| crowd5 (best crowd) | 3,542 | 0 | 122.2k (13.6k) | 1.00 | 14.0k | 4,639 | 11.85M | 40.9k | 28.1k | 7.1 % | |
| harsh_tr | 3,256 | 0 | 98.7k (10.3k) | 1.00 | 4.1k | 3,961 | 17.34M | 89.3k | 62.6k | 8.1 % | 35 / 460 ms |
| harsh | 3,077 | 0 | 97.2k (11.0k) | 0.97 | -6.6k | 4,130 | 17.23M | 89.4k | 62.4k | 8.4 % | 35 / 442 ms |
| bhavay | 2,668 | 0 | 94.1k (9.2k) | 1.00 | 10.2k | 3,790 | 16.39M | 90.1k | 66.1k | 8.3 % | 35 / 446 ms |
No penalties, breaches, halts, stops or slow warnings for any candidate. Machine: tick lateness p50 16.7 ms, CPU 2.60 of 6, throttled 22 %.
Paired (30 sessions): harsh_v1 - raj_v3 PnL +7.4k (se 8.8k, t +0.8; 18/30 ahead), orders -476 (t -1.3), notional -0.33M
(t -0.3): a tie. Both beat harsh by ~+135-143k PnL (t +12 to +17.5, 29-30/30 ahead), +5.1-5.6k orders, +13M notional.
harsh_tr - harsh +1.5k (t +0.4), harsh - bhavay +3.1k (t +0.7): noise.
Verdict: the new bots (rival-impact tracker + bridge; harsh_v1 adds intra-interval trades) are a step change (~2.4x PnL and
~2.3x flow vs the E11 winner). harsh_v1 vs raj_v3 undecided: harsh_v1 more PnL and P(1st) 0.80 but 3.2x the exchange orders
(164k / session; live message-rate risk, it has a guard) and a worse worst session (81k vs 136k); raj_v3 steadier, more
orders. E14 (100 sessions) decides.
NOTE: E7-E12 used the KIT impact half-lives. A claim (harsh_r8 README) that live half-lives are half the kit's is unverified
(user disputes it); the backtester keeps the kit's values (`HALF_LIFE_MULT` 1.0) until the R7 live logs show otherwise.
harsh_v1's intra-interval fading was tuned with halved half-lives (hl_mult 0.5).

## E12b (2026-11-25 00:03): the E12 field on 30 fresh synthetic sessions (seeds 855000.., 3 at a time, kit half-lives)

Same field (`round8/fields/bt_e12.json`), new sessions, to confirm E12. Stopped at 03:05 after 15 sessions (user), to start the
ideas stage 1 early. Ran under heavy load from another user's jobs (tick lateness p50 24 ms vs 16.7 in E12, reaction ~1.5x).
At 12 sessions: raj_v3 236.1k (5,000 points, P(1st) 1.00, 9,060 orders) vs harsh_v1 180.6k (4,575; 7,457 orders); paired
harsh_v1 - raj_v3 -55.6k (se 13.2k, t -4.2), the reverse of E12 (+7.4k): harsh_v1's intra-interval trades need speed, so the
loaded machine likely hurts it most (not proven: other sessions too). raj_v3 - harsh +126.4k (t +10.9).

## Live impact half-lives vs the kit (2026-11-24/25, `round8/analysis/live/hl_estimate.py`)

Claim checked: "live half-lives are half the kit's" (round8/harsh/README.md on harsh_r8). Method: a formula product's fair is
its formula of the legs' fair prices, so g = log S_p - log(W S_legs) = own impact - weighted leg impacts (fair moves, incl.
customer information, cancel). Impact jumps are observed at impact-only price versions; each decays with a lognormal
half-life (sigma 0.4) around m x kit; best m minimises the residual of g's changes. Quiet windows (no new jump on the product
or its legs, |g| >= 15 bps) avoid the bias from bots trading the small formula gap.
| round (sessions) | L = 2 ticks | L = 4 | L = 6 | L = 8 |
|---|---|---|---|---|
| R7 (13) | m 0.9 (n 5,187) | 0.7 (786) | 0.8 (171) | 0.5 (33) |
| R6 (8) | 0.9 (6,133) | 1.0 (1,071) | 1.5 (216) | 1.5 (30) |
All-window fits (biased low by gap trading) give 0.4-1.0 for R7. m = 0.5 is worse than m = 1 in every well-populated window.
Verdict: live half-lives matched the kits in R6/R7 (R7 maybe ~20 % shorter); no evidence for halving; keep HALF_LIFE_MULT 1.0.

## E13 (2026-11-25): live session logs R7 + R6, and the bot they suggest (`round8/LIVE_SESSIONS_ANALYSIS.md`)

Organisers' per-session logs (100 sessions each; raw data outside the repo in `~/imc_r8/live_sessions/`), decomposed per fill
into edge vs screen, outstanding impact paid / faded, and fair move to settlement (`round8/analysis/live/`; tables
`summary_r7/tables.md`, `summary_r6/tables.md`). Main numbers (R7, per session):
- Same flow, different price: we and 7882 (1st) both filled ~3.9k orders / ~12M notional; our flow cost 27.5 bps (−32.0k),
  7882's 16.7 bps (−20.4k). 7882's fills mark out ~+12 bps better over the 4-interval horizon in EVERY customer type
  (normal +9.0 vs our −3.1), so it chooses fills that agree with its own view of the move. 5709 (1st on PnL) took no smart flow.
- Exchange: we had the most alpha (395k gross) and the most costs (walk 107k, largest orders; outstanding impact 161k; fees
  42k): net 85k vs 95-105k for 7882 / 5709. Our trades after 1 s in the interval netted −5k. Speed was not decisive (first
  at the open 4-7 % for everyone; 0.23-0.45 s). R6: 8511 (1st on PnL) earned +160k by fading rivals' impact.
- Hidden settings, fitted to the fill prices: impact cap 0.002-0.010 (R7), 0.002-0.012 (R6) on the kit's log-k
  interpolation (backtester used 0.003-0.012); impact decay ~ the kit's half-lives (control run on our backtester with
  known kit means gives the same fit; halving not supported); customer limits top out at ~25 bps (fits LIMIT_BPS [3, 25]).
- Our backtester (E12, `summary_bt_e12.md`): harsh_v1 / raj_v3 customer fills mark out −11 to −25 bps over 6 intervals
  (crowd bot +10 to +20).
Fast simulator, solo vs (raj_v3, harsh_v1, bhavay) + mixed6 crowd, paired vs harsh_v1 (`round8/results/arena_e13/`):
| candidate (on harsh_v1) | synth 40 seeds 880000 | synth 40 seeds 881000 | real holdout 24 | fills / notional (holdout) |
|---|---:|---:|---:|---:|
| skew_bps 8 | −5.8k (t −0.7) | | | |
| skew_bps 0 | −10.4k (t −1.0) | | | |
| raj_v3 | −20.9k (t −2.7) | | | |
| q_alpha 0.7 | −4.3k (t −0.4) | | | |
| q_alpha 1.4 | +3.2k (t +0.4) | | | |
| **q_alpha 2.0** | **+13.5k (t +1.5)** | **+14.2k (t +1.3)** | **+6.1k (t +0.9)** | x1.09 / x1.16 |
| q_alpha 3.0 | | +8.8k (t +1.0) | −4.9k (t −1.2) | x1.14 / x1.24 |
| q_alpha 2.0 + skew 8 | | +5.6k (t +0.7) | +1.1k (t +0.2) | x1.08 / x1.15 |
New bot `round8/strategies/best_r8.py` = harsh_r8_v1 + `q_alpha` (weight of the expected move in the quotes only), default
2.0. The other levers the logs point to (lower relief skew; no late-interval trades, ~−3k in the backtester) did not
help or are too small. Pre-flight (history, zero, max) passed; 12-interval real-time smoke test with the E14 field clean.

## E14 (2026-11-25, queued): 100-session real-time test (`round8/fields/bt_e14.json`, seeds 860000..)

best_r8 (q_alpha 2.0), best_r8_qa3 (q_alpha 3.0, the flow-leaning variant), harsh_v1 (E12 winner), raj_v3 + 6 crowd + 13
impact dealers; hidden IMPACT_CAP [0.002, 0.010] (live R7 fit, E13), kit half-lives. `round8/backtest/remote/e14.sh` waits
for the E12b containers to finish (~05:45 IST), then runs 5 sessions at a time (~11-12 h, expected ~17:00-18:00 IST
2026-11-25), then writes `round8/results/bt_e14_report.md`, `bt_e14_full.md` and `bt_e14_decomp.md` (customer markouts and
exchange by time bucket, `round8/analysis/live/bt_decomp.py`).

## E15 (2026-11-25, stage 1 launched 17:17 IST): 13 ideas on the top 4 bots, 100 paired sessions each (`round8/IDEAS_TESTS.md`)

Top 4 from E14: raj_v3, best_r8_qa3, best_r8, harsh_v1. Every idea is a default-off option in `best_r8_ideas.py` (q_alpha 2 / 3 / 1
covers best_r8 / best_r8_qa3 / harsh_v1) and `raj_r8_v3_ideas.py`, generated by `round8/strategies/make_ideas.py`; plus
`harsh_r8_ideas.py` (not tested). Options: S1 `small_bonus`, S2 `vol_pow`, S4 `hl_lognorm`, S6 `settle_trunc` (new for these
bots) / `book_stop` / `end_intervals`, S7 `room_frac` (added after the E14 orders analysis: raj_v3's base-product positions
at its fills are ~0.37 of the interval limit vs ~0.80 for the harsh_v1 family), B1 `late_book`, B2 `b2_front` / `b2_k`, B3 `b3`,
B4 `b4`, B6 `ev_cut`; S3 = `gap_k`, S5 = loss_frac / lf_lo / lf_hi x0.7 / x1.3. B5 (live-like field) not built.
Checks: defaults identical to the parents on a paired 30-interval fast-sim session (all summary fields, all 4 bots +
harsh_r8); every option runs with 0 internal errors; pre-flight passed; 12-interval real-time smoke of both fields clean
(tick lateness p50 10-12 ms). B4 on 2 x 200-interval sessions (true horizon 6) settles on 6-7.
Running: fast sim (`ideas_fast.sh`, 8 CPUs, synth + holdout + B7 stress, ~22 h, ETA ~15-18 h IST 26 Nov) and real time
(`ideas_rt.sh`, fields bt_e15a / bt_e15b, 100 sessions each, 5 at a time, ETA ~16:30-18:00 IST 26 Nov). Results:
`round8/results/ideas/`. Stage 2 (26 Nov 20:00) combines the winners.

## E17 (2026-11-25, launched 21:00 IST): live-session ideas L1-L7 on best_r8 / raj_v3 (`round8/LIVE_IDEAS_RESULTS.md`)

Ideas stage 1 was stopped and stage 2 cancelled (no E16). Seven ideas from the R7/R6 live logs (E13), each a default-off option in
`round8/strategies/best_r8_live.py` / `raj_r8_v3_live.py` (generated by `make_live.py`):
- L1: refuse or widen smart customers.
- L2: weigh fills against our expected move harder, or refuse them.
- L3: per-size value offsets.
- L4: book orders capped per row, the rest re-priced on later rows.
- L5: hold back part of the book and follow the crowd's push on row 1.
- L6: no gap trades after 2 s.
- L7: fade vs follow sizing of gap trades.

Defaults are identical to the parents (`round8/analysis/live_check.py`, 30-interval paired session, PnL to the cent). All options
had 0 internal errors. Pre-flight passed for both files. A 12-interval real-time smoke test of 10 variants was clean (tick p50 8 ms).
A first L4 with fixed limits lost heavily in the smoke run (late chunks pay the rivals' stacked impact), so the chunks are now
re-priced at the current screen.

Pipeline `round8/backtest/remote/e17.sh` (detached):
- Fast sim: 20 variants x 100 paired seeds, synth 910000.. + real holdout 915000.., 20 CPUs, about 4-5 h. Output:
  `round8/results/live/fast_report.md`.
- Selection by a rule fixed in advance (`live_select.py`): t(synth) >= 1 and t(holdout) >= -1, or a points-proxy gain >= 25 on
  both scenarios with t >= -0.5 on both. At most 6 ideas, plus a combo per bot.
- Field `round8/fields/bt_e17.json`: the selected ideas plus bases best_r8, best_r8_qa3, harsh_v1, raj_v3, then crowd and impact
  fillers to 23.
- Real time: a 12-interval smoke test, then 100 sessions, 5 at a time, seeds 920000.., cap [0.002, 0.010], kit half-lives.
- Results in `round8/results/bt_e17_{pairs,full,report,decomp}.md`. ETA: fast sim ~00:30, E17 ~12:30-14:00 IST 26 Nov.

## 2026-11-26: fast simulator removed; real-time backtester only (`round8/TESTING.md`, `AGENTS.md`)

Team decision after E14 / E17: the fast simulator (no latency) ranked bots the wrong way round (E13 fast: harsh_v1 +20.9k over
raj_v3, best_r8 +13.5k more; real time E14: raj_v3 +15.8k over harsh_v1 (t +5.0), +4.6k over best_r8; E17 at 27 sessions:
raj_v3 +18k over best_r8) and its idea verdicts did not survive real time (L1off: +16-20k, t +3 fast; +1-2k, t +0.3 real
time). Deleted: round6/sim/ (and the teammate copy), round8/analysis/{arena8,tune8,screen8,ideas_fast,ideas_check,ideas_plan*,
live_fast,live_plan*,live_select,live_check}.py, round7 arenas / h2h / holdout scripts, round7/perf recording tools (record,
replay, ab, difftest, liveshape, runner_bench, ctrl, h2h, arena_exact, export_synth400), round8/backtest/remote/{pipeline,
ideas_fast,ideas_guard}.sh. `round8/fields/make_bt_field.py` now holds the crowd settings itself (identical field). Results made
with the fast simulator (E1-E5, tune stages, screen, E13 arena, fast steps of E15 / E17) are not evidence.

E17: 3 sessions (920013, 920014, 920029) moved to `round8/results/bt_e17_excluded/` (other users' logins overlapped them:
lpl 00:35-00:57 with a CPU spike at 00:50, digis desktop 02:17-02:30; tick p99 111.9 / p50 29.5 ms, crowd reaction 304-315 ms
vs <= 280 elsewhere); the cumulative chunk loop re-runs their seeds.

## E17 final (stopped 2026-11-26 06:45 at 57 of 100 sessions, user: enough): `round8/results/bt_e17_full.md`, `bt_e17_pairs.md`

| bot | points (5-95 %) | P(1st) | PnL (se) | orders | cust. notional |
|---|---|---:|---:|---:|---:|
| raj_v3 | 4,206 (4,031-4,390) | 0.94 | 202.3k (5.2k) | 5,785 | 20.74M |
| R_L1off (smart_off) | 3,818 | 0.06 | 201.5k (5.6k) | 4,946 | 19.11M |
| R_L2c (l2_cut 10) | 3,703 | 0.01 | 223.7k (7.8k) | 4,106 | 16.53M |
| R_LC (both) | 3,341 | 0 | 238.2k (7.5k) | 3,064 | 12.37M |
| best_r8_qa3 / harsh_v1 / best_r8 | 3,051 / 2,914 / 2,828 | 0 | 182.7k / 179.6k / 184.0k | 4,463 / 4,428 / 4,158 | 16.6 / 17.6 / 15.8M |
| B_LC / B_L2c / B_L1off | 2,724 / 2,613 / 2,512 | 0 | 227.9k / 207.0k / 186.9k | 1,759 / 2,339 / 3,444 | 8.9 / 11.7 / 14.7M |
L2c: +21-24k PnL (t ~ +4) for -1,650 to -1,780 orders; both ideas +36-45k (t ~ +7.5) for -2,400 to -2,700 orders; L1off noise
on PnL, -700 to -840 orders. raj_v3 the best base and 1st on points. Machine: tick p50 26.7 ms; 3 disturbed sessions re-run.

## E18 (2026-11-26 06:50 IST): L2c's PnL with raj_v3's flow (`round8/fields/bt_e18.json`, 50 sessions, seeds 930000..)

All from `round8/strategies/raj_r8_v3_live.py` (make_live.py; new default-off options `l2_minq` = the cut only for RFQs of at
least this size, `lq_alpha` = weight of the expected move in the quote value; default path unchanged by construction):
raj_v3, R_L2c (cut 10 bps), R_L2c20, R_L2c30 (cut only the most adverse), R_L2cBig (cut 10 only for size-10 RFQs: loss scales
with notional, an order counts the same at any size), R_L2c_bonus (+ order_bonus 9, x1.5), R_L2c_flow13 (+ flow budget x1.3),
R_qa2_L2c (+ lq_alpha 2); 6 crowd + 9 impact dealers; live R7 impact cap, kit half-lives. Pre-flight passed; 12-interval smoke
clean (tick p50 8.2 ms). `round8/backtest/remote/e18.sh`, interim tables at 25 sessions. Results: `round8/results/bt_e18_full.md`.
E18 result (done 12:28, 50/50 sessions, all clean: tick p50 13.0 ms, max 14.6; no stops / breaches / halts):
| bot | points (5-95 %) | P(1st) | PnL (se) | orders | cust. notional | PnL diff vs raj_v3 (t) | orders diff |
|---|---|---:|---:|---:|---:|---:|---:|
| raj_v3 | 3,818 (3,653-3,925) | 0.63 | 211.3k (6.4k) | 6,207 | 20.61M | | |
| R_L2c20 | 3,693 | 0.01 | 228.5k (9.0k) | 4,547 | 19.44M | +17.2k (+3.5) | -1,660 |
| R_L2cBig | 3,561 | 0.13 | 208.8k (6.8k) | 6,320 | 19.22M | -2.5k (-0.8) | +113 |
| R_L2c_bonus | 3,504 | 0 | 263.2k (9.4k) | 2,716 | 12.19M | +51.9k (+10.5) | -3,491 |
| R_L2c30 | 3,502 | 0.01 | 203.5k (6.9k) | 5,646 | 22.28M | -7.8k (-2.2) | -561 |
| R_L2c | 3,433 | 0.03 | 263.2k (9.6k) | 2,781 | 12.63M | +51.9k (+9.9) | -3,426 |
| R_L2c_flow13 | 3,381 | 0.07 | 262.4k (9.3k) | 2,799 | 12.70M | +51.1k (+8.8) | -3,408 |
| R_qa2_L2c | 3,348 | 0.13 | 262.3k (9.9k) | 2,854 | 12.82M | +51.0k (+8.7) | -3,353 |
The bonus / flow x1.3 / lq_alpha 2 add-ons change nothing on top of the 10 bps cut (all ~263k, ~2,800 orders). Points in this
field are distorted: four near-identical ~263k bots share the top PnL ranks. Scored ALONE on the official R7 table (each bot's
PnL / orders / notional ratios to raj_v3 applied to a row; other 22 teams as published, PS rule reproduces the official 7882 /
3089 totals): with raj_v3 at our R7 level, raj_v3 3,008 (5th), L2c20 2,994, L2c / combos 2,921 (6th); with raj_v3 at the R7
winner's level, raj_v3 4,095 (1st), L2c20 3,915, L2cBig 3,795, L2c / combos 3,502-3,585 (2nd-3rd). Trading flow for PnL at
these rates loses points against the real field: raj_v3 stays the pick; R_L2c20 the only close alternative.

## E19 (2026-11-27 17:35, stopped at 15 of 30 for E20): harsh_r8_v2 (branch harsh_r8, feb1afa) vs raj_v3 and contenders

`round8/fields/bt_e19_h.json`, seeds 940000.., two other users' jobs on the machine (tick p50 19-21 ms). At 15 sessions (paired vs
raj_v3): harsh_v2 -10.2k (t -1.6), +401 orders; v2_f16 -25.3k (t -4.5); v2_qpos -8.8k, +640 orders; v2_qa3 +3.2k; R_L2c20 +36.2k
(t +3.9), -984 orders; R_qa2_L2c +43.5k, -1,839 orders; best_r8_qa3 -4.6k; harsh_v1 -21.0k. Live-like grid vs raj_v3: R_L2c20 +89,
v2_qpos +43, v2_qa3 +37, harsh_v2 +23, v2_f16 -73, R_qa2_L2c -220.

## E20 (2026-11-27 19:34, done 22:57): untested ideas on raj_v3 (`round8/fields/bt_e20.json`, 30 sessions, seeds 960000..)

Clean (tick p50 max 13.2 ms, no stops / slow warnings). Paired vs raj_v3: gamma25 -4.4k (t -1.5), gamma15 -2.4k (-0.5; -339
orders t -3.3), skew30 -20.1k (t -4.7), close5 (end_intervals 5, book_stop 3) +0.5k (t +0.1), close8 (8 / 5) -2.6k (t -0.5; the
+3.8k at 15 sessions vanished). Points: raj_v3 4,787 (P(1st) 0.73), close5 4,390, gamma25 3,892, skew30 3,717, gamma15 3,703,
close8 3,509; live-like vs raj_v3 all negative (close5 -54, close8 -110). No idea improves raj_v3: submit raj_v3.
