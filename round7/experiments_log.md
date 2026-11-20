# Round 7 experiments

Paired comparisons on identical sessions (same seeds). Synthetic sessions for tuning (`--round r7 --source synth`),
the history replay (`--source replay`, 289 intervals, real RFQs) for confirmation. PnL per session unless stated.

## 2026-11-15

### E1. Port of the R6 final to R7 (replay, 6 x 100 intervals, informed field, `results/smoke_replay.json`)

| bot | PnL | se | fills | notional | fees | impact | inventory |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `kalp_r7_port` (R7 rules, roster, horizon 4) | **42,150** | 839 | 9,227 | 17.4M | 6,340 | 27,585 | 76,287 |
| `3089_round6.py` unported (no formulas match) | 8,556 | 1,379 | 11,200 | 23.3M | 1,100 | 2,918 | 12,651 |
| `r7_participant.py` starter | 1,806 | 55 | 924 | 1.4M | 281 | 593 | 84 |

- The unported bot still passes pre-flight and still wins more flow, but with every product treated as independent it has no
  formula book and no leg projection: 20 % of the PnL. Porting the constants is worth ~34k per 100 intervals.
- The port's flow edge vs fair is ≈ 0 (−213) with a positive markout on dumb and neutral flow; the money is inventory
  (the alpha book and the aligned fills), as in R6.

### E2. Customer horizon on the real history (replay, 6 x 289 intervals, seeds 7200, paired; `results/replay_horizon.txt`)

| `kalp_r7_port` horizon | PnL | se | diff vs 4 | se | fills | notional | inventory | impact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **4** (the R7 estimate) | **161,083** | 1,423 | | | 27,415 | 52.1M | 258,822 | 79,626 |
| 5 (the R6 value) | 144,210 | 1,253 | −16,873 | 2,310 | 27,724 | 53.0M | 232,139 | 71,538 |
| 3 | 152,918 | 609 | −8,165 | 1,571 | 28,791 | 56.0M | 230,506 | 62,572 |

- The 40-row peak of the EDA is real money: the R6 horizon would cost ~10 % of the PnL on live-like data. Horizon 4 stays.
- The replay's only randomness is the rivals' quotes and the customers' limits, so the se understates the live spread; the
  ranking is what matters here.

### E3. Horizon and profile learner, synthetic (16 x 200 intervals, seeds 7100, informed field, paired; `results/g1_horizon.txt`)

| config | PnL | diff | se | fills | notional | inventory | impact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **port (horizon 4)** | **123,475** | | | 18,873 | 36.0M | 187,504 | 52,590 |
| horizon 5 | 117,969 | −5,506 | 2,937 | 18,754 | 36.2M | 175,013 | 47,104 |
| horizon 3 | 112,044 | −11,431 | 2,739 | 19,736 | 38.8M | 162,458 | 41,320 |
| profile_learn off | 123,850 | +375 | 3,298 | 19,930 | 39.2M | 182,249 | 47,271 |

- Same ordering as the replay (E2). The per-lag profile learner neither helps nor hurts with the right horizon; it stays on
  as insurance in case the live horizon differs from the history's.

### E4. Exchange book and capacity, synthetic (16 x 200, seeds 7100, informed field, paired; `results/g2_book.txt`)

| config | PnL | diff | se | fills | inventory | impact | fees |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **port** (γ 1.5, cap 0.97, book_frac 1.0, hedge_frac 0.99) | **123,475** | | | 18,873 | 187,504 | 52,590 | 11,854 |
| book_gamma 1.0 | 123,094 | −382 | 1,220 | 18,190 | 192,254 | 56,784 | 12,791 |
| book_gamma 2.5 | 117,609 | −5,866 | 1,364 | 20,003 | 170,725 | 43,258 | 10,070 |
| cap_frac 0.9 | 119,797 | −3,678 | 1,292 | 18,488 | 181,068 | 50,269 | 11,637 |
| book_frac 0.7 | 115,156 | −8,319 | 2,037 | 20,169 | 170,627 | 44,582 | 10,964 |
| hedge_frac 0.9 | 118,193 | −5,283 | 912 | 19,401 | 182,314 | 51,042 | 13,353 |
| book_formula off | 25,104 | −98,371 | 9,389 | 21,112 | 34,580 | 7,198 | 956 |

- The deeper formula tree and the tighter formula limits do not move the optimum: the R6 book settings stay. The formula
  book is ~80 % of the PnL on R7 (as on R6), so the port's RULES_R7 is the single most important line of the file.
- No penalties or breaches in any configuration (worst-case sizing holds with max-risk penalties up to 346 per unit).

### E5. Robustness of the port, synthetic (8 x 200, seeds 7400; `results/robust_*.txt`)

| scenario | PnL | se | p(loss) | fills | notional | edge vs fair | inventory | impact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| informed field (E3 base, 16 sessions) | 123,475 | 11,745 | 0.00 | 18,873 | 36.0M | 416 | 187,504 | 52,590 |
| fierce field | 123,835 | 6,655 | 0.00 | 17,706 | 32.5M | −10,266 | 194,217 | 48,693 |
| customers half as informed (acc_mult 0.5) | 26,972 | 3,899 | 0.00 | 21,732 | 47.0M | 1,964 | 43,805 | 14,423 |
| customers uninformed (acc_mult 0) | −2,502 | 6,685 | 0.62 | 20,671 | 46.7M | 3,999 | −2,597 | 3,054 |

- Same shape as R6 (E37/E40 there): rivals quoting through fair cost 10k of flow edge but nothing in PnL; with no information
  in the flow the gate switches the alpha off and the bot ends ≈ 0 instead of losing. The only cliff is still "no alpha live".

### E6. Mixed crowd arena (6 rivals built from `kalp_r7_core`: 3 legs racers + 3 balanced-like; 8 x 100 intervals, seeds 7300,
candidate always last in the trade order; `results/arena_mixed6.txt`)

| candidate | PnL | se | diff | se | fills | notional | inventory | fees | impact | ex_units | pen | crowd avg PnL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **port** | **12,171** | 5,993 | | | 1,388 | 3.65M | 56,025 | 5,240 | 33,717 | 108,152 | 37 | 2,128 |
| fade off | −4,306 | 4,143 | −16,478 | 3,623 | 1,274 | 3.34M | 29,302 | 1,807 | 27,244 | 31,277 | 0 | 2,443 |
| horizon 5 | 6,877 | 9,078 | −5,294 | 5,555 | 1,401 | 3.81M | 30,802 | 4,208 | 15,545 | 91,320 | 20 | 2,336 |

- Against racers the fade of rivals' impact is again the largest edge (R6 E27 found the same); it stays on.
- The crowd takes most of the exchange pie (12k vs 123k solo per 100-200 intervals, same as R6's crowding result).
- The port paid 37 of interval penalties per session in the crowd (0 solo): corrective hedges arriving after the checkpoint
  when rivals have moved the price; small, kept in mind for the live latency case (R6 E44).

### E7. Organisers' runner checks (`r7_demo.py`, real time; `results/demo_max.txt`, `results/demo_zero.txt`)

- `--check-only`: pre-flight passed (334 quote-through-fair warnings, by design; the R6 final gives 348 on R6).
- `--rfq-mode max --intervals 6 --opponents 2`: no timeouts, no penalties, 1,104 customer trades (2.1M notional), 7.0M exchange
  notional, book walk 2,826 (4.1 bp) + fees 1,393; PnL −1,181 over 6 intervals (the 4-interval alpha has no time to pay and
  the position is marked at fair at the close). 1,286 `LIMIT` rejects = limit-priced book chunks whose walk exceeded the
  limit, as on R6 live (3,600+ per session there, `round6/results/teammates/`). Expected behaviour.
- `--rfq-mode zero --intervals 6`: no RFQs -> no signal -> no trades, PnL 0, no errors.

### E8. Flow-share controller and bonuses, synthetic (16 x 200, seeds 7100, informed field, paired; `results/g3_flow.txt`)

| config | PnL | diff | se | fills | notional | edge vs fair |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **port** (order 6, vol 6 bps, share 0.15, loss_frac 0.08, budget 5) | **123,475** | | | 18,873 | 36.0M | 416 |
| share_target 0.10 / 0.20 / 0.25 | 123,475-123,526 | 0-50 | 50 | 18,873-18,883 | 36.0M | 416 |
| order_bonus 3, vol_bonus 3 | 130,403 | +6,928 | 1,004 | 16,345 | 28.5M | 3,520 |
| order_bonus 10, vol_bonus 10 | 117,170 | −6,305 | 1,246 | 19,256 | 40.1M | −2,632 |
| loss_frac 0.15 | 123,938 | +463 | 301 | 18,999 | 36.2M | 352 |
| bonus_budget 20 | 123,815 | +340 | 373 | 19,095 | 36.4M | 350 |

- Solo the share controller is inert (our share of RFQs is ~65 %, above any target); it only acts in a crowd, as intended.
- The bonus frontier is R6's (E10 there): 3/3 buys +5.6 % PnL for −13 % orders and −21 % notional; 10/10 buys +2 % orders
  and +11 % notional for −5 % PnL. With half the round's points on volume and orders and PnL ranks insensitive to ±5 %,
  **6/6 stays** (the R6 decision).

### Decision (2026-11-15): `kalp_r7_final.py` = the port, unchanged -> `final_submission/3089_round7.py`

Every R6 final setting re-tested on R7 is at or within noise of the optimum (E3, E4, E6, E8); the round-specific changes are
the constants (RULES_R7, SPECS_R7, GROUPS_R7, VOL_BPS_R7), the roster (ROSTER_R7) and the customer horizon (4). Pre-flight,
max- and zero-RFQ demos pass (E7). Robustness as R6 (E5).

### E9. Headline: full 400-interval sessions, solo, synthetic, informed field (8 sessions, seeds 7500; `results/final_400.txt`)

| bot | PnL | se | sd | p(loss) | fills | notional | fees | impact | inventory | penalties |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **final (= port)** | **273,943** | 21,549 | 60,951 | 0.00 | 38,768 | 77.6M | 25,128 | 106,718 | 404,391 | 2 |
| starter | 7,492 | 193 | 545 | 0.00 | 3,892 | 6.3M | 1,235 | 2,567 | −97 | 0 |

- R6 balanced_hf scored 329k solo on R6 sessions (R6 E13); R7's 274k reflects 13 % less flow (cap 280) and the shorter horizon
  (less alpha per RFQ). Session sd 61k, no losing session in 8.

### E10-E40. IDEAS.md tests A-F (2026-11-15): full tables in `IDEAS_RESULTS.md`, every row in `results/ideas/all_results.csv`

- 34 tests, 106 result rows, plus a replay confirmation (Rr) of the 10 synthetic winners. The only replay-confirmed PnL change:
  bonus split order 3 / vol 10 bps, +6,316 per 289 intervals (z 6.2), at −6.7 % fills and −4.7 % notional. Everything else
  is a tie on the replay or worse. Robustness (D): positive in all 14 hidden-setting scenarios, max call 33 ms at 280 RFQs.
  No decisions taken; the final is unchanged.

### E41. Analysis of the idea tests + follow-ups X1-X5 (`IDEAS_RESULTS.md`, "Analysis and decisions")

- Order bonus 3: replay +6.3k (z 6.2), fresh synthetic +2.6k, but mixed crowd −2.2k (z −1.4; inventory 45.0k -> 41.6k: aligned
  customer fills are the cheapest alpha inventory in a crowd). Points check on R4/R5 tables: +31 / +132 points if the solo gain
  held live. Not adopted; revisit with the R6 results.
- Prior 5,000 / alpha 1.3: synthetic +6-7k (partly built into the sim), replay +0.5-1.5 % (z 1.4), crowd 0 with +36 % impact,
  uninformed −3.1k. Not adopted.
- Event settings all tie with customers that do not foresee events; B2 and event_pad anomalies explained (not bugs).
- **Final unchanged.**

## E42 (2026-11-15): train/holdout split and synthetic test of the candidates

History split at interval 150 (generator and roster fitted on 1-150, holdout 151-289 replayed). Final: holdout 82.7k vs train half 70.5k (generalises); customer accuracies corr 0.973 between halves. ord3_vol10 wins solo, loses in crowds (clone crowd -11.5k z -2.2): rejected. prior 5000 + alpha 1.3: synth +14.6k, clone crowd +16.2k, holdout +4.8k, but train half -1.3k, mixed crowd -0.3k, uninformed -3.1k: reserve candidate if R6 live shows customers keep their demo accuracies. Final unchanged. Details: round7/HOLDOUT_RESULTS.md.

## 2026-11-17: R6 official results (analysis and plan: `R6_RESULTS.md`)

### E43. Sim calibration against live R6
R6 submission in the R6 sim, mixed6 crowd, per 400 intervals: `informed` field 138k / 7,400 fills, `war` 156k / 5,200, `war` x4
137k / 2,600; live 106k / 1,757. Exchange side roughly right; live flow far tighter than any field we tuned against.

### E44. Incremental book (`kalp_r7_x.py`, `book_mode="incr"`; solo 11 x 200, seeds 7100): rejected
port 116.8k; incr −3.9k (se 2.7k); incr γ 1.0 −4.3k (2.5k); γ 2.5 −11.2k (2.4k); incr_w 0.5 −2.7k (2.2k). Inventory PnL unchanged, fees +3k.

### E45. Flow budget in a live-like field (`war` x4, mixed6, 10 x 150, seeds 8300)
port 45.9k / 887 fills / 1.88M; loss_frac 0.20 + boost_max 10: −7.1k (2.5k) / 1,345 / 3.03M; loss_frac 0.35 + boost_max 20:
−9.4k (1.8k) / 1,866 / 4.12M; + share_target 0.30: −12.1k / 1,322 / 3.85M; order 0 / vol 30: −9.4k / 1,195 / 4.17M;
order 30 / vol 0: −9.8k / 1,414 / 3.74M. R6-table what-if for x2.1 flow at −20 % PnL: +399 points. No decision yet.

### E46. Flow budget at short and long windows (`war` x4, mixed6, R7; 22 x 100 int seeds 8500, 11 x 400 int seeds 8600)
`python -m round6.sim.arena_pair --round r7 --crowd mixed6 --field war --opts '{"field_scale":4}' ...`; F1 = loss_frac 0.35 + boost_max 20,
F2 = loss_frac 0.6 + boost_max 40, on `kalp_r7_final.py`.

| window | bot | PnL | diff (se) | fills | cust. notional | edge vs fair |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 100 int | final | 16.8k | 0 | 560 | 1.18M | −3.5k |
| 100 int | F1 | 14.8k | −2.0k (1.6k) | 1,069 | 2.40M | −7.8k |
| 100 int | F2 | 13.0k | −3.8k (1.4k) | 1,234 | 2.64M | −8.5k |
| 400 int | final | 101.2k | 0 | 1,647 | 3.96M | −12.5k |
| 400 int | F1 | 84.8k | −16.4k (5.2k) | 3,263 | 8.97M | −32.1k |
| 400 int | F2 | 73.0k | −28.2k (3.9k) | 4,722 | 12.31M | −43.8k |

- **Calibration:** at the live length this field reproduces R6 live (final 101k / 1,647 fills vs live 106k / 1,757). Use it for flow decisions.
- **The window matters:** the cost per extra fill is ~4 in 100-interval sessions and ~10 in 400-interval ones (F1), because the budget
  is `loss_frac` x the positive running PnL, which grows over the session. Short-session tests understate the price of flow by ~2.5x.
- Exchange side unchanged (inventory, fees, impact, exchange units all within 1 %); the whole cost is edge given to customers.
- R6-table points (others fixed; `r6_points_whatif.py`): F1 (x0.84 PnL, x1.98 orders, x2.26 notional) +399, PnL rank 3rd -> 4th;
  F2 (x0.72, x2.87, x3.10) +496, same PnL rank. Marginal F1 -> F2: +97 points for −11.8k/session. No decision yet; final unchanged.

### E47. Does F1 survive rivals that also buy flow? (R7, `war` x4, 11 x 400 int, seeds 8600; crowds added to `arena_pair.py`)
Rivals `F1R` / `F2R` = our final's settings with F1's / F2's flow budget, built from `kalp_r7_core.py`.

| crowd | final PnL | F1 PnL | diff (se) | fills final -> F1 | notional final -> F1 | crowd PnL (final / F1 run) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| mixed6 (E46, live-calibrated) | 101.2k | 84.8k | −16.4k (5.2k), −16 % | 1,647 -> 3,263 | 3.96M -> 8.97M | 17.7k / 19.1k |
| flowbuy6 (3 racers + 3 F1R) | 73.2k | 57.2k | −16.0k (5.9k), −22 % | 1,334 -> 2,173 | 2.89M -> 6.39M | 26.2k / 22.9k |
| flowbuy6x (3 racers + 3 F2R) | 76.7k | 53.0k | −23.8k (6.3k), −31 % | 1,340 -> 1,946 | 2.78M -> 5.83M | 21.3k / 20.6k |
| flowclone6 (6 F1R) | 34.9k | 10.2k | −24.7k (8.9k), −71 % | 1,457 -> 1,554 | 2.66M -> 4.03M | 13.4k / 13.5k |

- With half the field buying flow, F1 still takes x1.45-1.6 the fills and x2.1-2.2 the notional, stays clearly positive (53-57k)
  and still scores +399 on the R6 table. Flow-buying rivals lower everyone's PnL mostly through exchange impact (181k vs 156k).
- Only a field of six copies of our own engine, all buying flow, breaks it: +7 % fills for −71 % PnL (10k ± 12k, near the cliff).
  The final itself drops to 35k there. Judged unlikely: live R6 already had six ~10 % share teams, which mixed6 x4 reproduces.
- **Decision (2026-11-17, user: "if yes, go with F1"): F1 is the R7 final.** `build.py` FINAL7 = FINAL6 + loss_frac 0.35, boost_max 20;
  previous file kept as `round7/final_submission/candidates/3089_round7_prev_lf008.py`. Pre-flight passed (same 334 through-mid warnings as before).

### E48. Speed and memory of the final, same outputs (2026-11-17; tools in `round7/perf/`)
`record.py` records every callback of a bot in a crowded sim session (live message shapes, fake wall clock); `replay.py` replays
the calls into other versions, times each callback and compares every output; `runner_bench.py` pushes the same calls through the
organisers' `rfq.runner.Worker` (spawned process, pipe, the runner's validation and JSON), which is what the live runner waits for.

**Same behaviour.** Three recordings (flowbuy6 100 int uniform RFQs, flowbuy6 60 int at 280 RFQs, mixed6 80 int; 52k callbacks):
every `on_market` / `hedge` output identical, and the same quotes live at the exchange after every `quote()` call. Solo sim
(6 x 80) and a flowbuy6 arena (6 x 60): identical PnL, fills and notional. Pre-flight passes with the same 334 through-mid
warnings (same quotes; only the dict order differs).

**BLAS threads are the main lag risk.** numpy's OpenBLAS starts one thread per core unless told otherwise. Our matrices are tiny
(300 x 50, 50 x 50), so threads only add synchronisation: `hedge` 8.5 ms instead of 0.6 ms. E33's "live is single-threaded"
was never shown. The bot now sets `OPENBLAS_NUM_THREADS` etc. to 1 at the top of the file, before `import numpy` (the runner's
worker imports numpy through the bot file, so this takes effect). The kit's pre-flight forbids `ctypes`, so a process that
imported numpy earlier cannot be fixed from inside the bot.

Round trips through `rfq.runner.Worker` (rec_max, first 9,000 calls, ms):

| callback | BLAS unpinned: before | after | BLAS pinned: before | after |
| --- | ---: | ---: | ---: | ---: |
| `on_market` (mean) | 10.7 | **4.0** | 3.8 | 3.8 |
| `quote` (mean / p99 / max) | 7.9 / 24.3 / 32.7 | **2.8 / 8.3 / 9.6** | 2.8 / 8.3 / 15.4 | 2.7 / 8.2 / 11.2 |
| `hedge` (mean / p99) | 13.3 / 21.3 | **3.1 / 6.0** | 2.9 / 5.8 | 2.8 / 5.5 |

Real-time demo (`r7_demo.py --rfq-mode max --intervals 14`, BLAS at numpy's default, one run each, indicative only): stale
price updates skipped 21 -> 8, late messages 3 -> 0, customer trades 2,864 -> 2,876, no slow-call warnings in either run.
With BLAS pinned, ~2 ms of every round trip is the runner pickling the ~71 KB market (all 300 product specs) into the worker;
no bot can change that. Bot compute alone (`replay.py`, single-threaded, min of 3 replays):

| | `on_market` | `quote` mean / max | `hedge` | tracemalloc peak |
| --- | ---: | ---: | ---: | ---: |
| rec_u before -> after | 0.98 -> 0.86 ms | 0.86 / 20.3 -> 0.66 / 3.2 ms | 0.68 -> 0.65 ms | 11.2 -> 10.4 MB |
| rec_max before -> after | 1.17 -> 1.11 ms | 1.23 / 17.9 -> 0.89 / 3.6 ms | 0.79 -> 0.74 ms | 13.5 -> 12.6 MB |

What changed (all exact):
- **GC:** `gc.freeze()` after setup, so the per-interval collections skip the ~100k setup objects (quote's worst case 20 ms -> 3.5 ms).
- **`quote()`:** the sdk's Decimal `round_quote` (2.1 us x 280) is vectorised. It falls back to the sdk when the quotient is within
  1e-6 of a tick: 0 mismatches in 1.6M test prices. The limit pass runs on Python floats. `None` is only sent to withdraw an RFQ
  we quoted earlier in the interval: `set_quote(None)` is a no-op otherwise, and the runner pays for every entry.
- **`on_market()`:** returns as soon as the items are built. The impact bookkeeping, the in-flight record and the reconciliation
  state run at the start of the next callback (`_flush`, before anything reads them). Two of the three impact-ring einsums wait
  until then too. RFQ intake uses C-level field extraction, an `issuperset` check and one vectorised add over the horizon rows.
- **`hedge()`:** `_trade` / `_allowed` / `_book` / fade on Python floats, with cached group caps and row views (35 trades per call:
  1.2 s -> 0.37 s profiled). The in-flight record moves to the next callback. The hybrid solve skips its masks when every price
  is valid, and its regulariser is precomputed.
- **Memory:** decay tables built in blocks (setup peak 8.6 MB -> 1.4 MB). The seen-RFQ set keeps two intervals (it grew to ~56k
  ids per 400-interval session). The 300 x 300 blend matrix is only built for `fair_mode="blend"`.

Not done, because each one changes behaviour:
- **Fewer hybrid passes.** This would save 0.17 ms per `hedge`/`quote`, but the solver does not converge in 3 passes. One call
  from the same start differs by 0.1-0.2 bps median and up to 27 bps on single products. Over a session the warm start makes the
  fair path-dependent: 1-pass and 3-pass runs end up ~100 bps apart on the worst product. A strategy question, untested for PnL.
- **Fewer book chunks.** 480 items cost the runner ~0.7 ms; E36 kept 3 chunks on PnL.
- **No `on_customer_result`.** Each of the 280 per-interval results is a ~0.08 ms round trip, ~20 ms after every match, but the
  learner needs them.

`build.py --sync` now needs `--force`: re-deriving the body from R6 would drop this work.

## E49 (2026-11-17): shared-arena confirmation of the final, higher-flow variants

`round7/perf/h2h.py`: 11 dealers in the same sessions (final_new, final_pre_speed, prev_lf008 = pre-F1, flow_F2 = loss_frac 0.6 /
boost_max 40, flow_F3 = loss_frac 1.0 / boost_max 80, plus the mixed6 crowd r0-r5), `war` x4, R7 synthetic, RFQs 0-280, random call order,
**100 intervals** (1000 x 400 would take ~8 h). Stopped at **516 sessions** (seeds 40000+). `ctrl.py` (identical copies) and
`arena_exact.py` (6 x 400 paired new vs old) were the earlier noise controls.

| Bot | mean PnL (se) | loss % | notional | mean rank /11 |
| --- | ---: | ---: | ---: | ---: |
| final_new | -8,199 (831) | 67 | 1.34M | 6.89 |
| final_pre_speed | -8,035 (832) | 65 | 1.32M | 6.98 |
| prev_lf008 | -5,349 (922) | 63 | 0.69M | 6.08 |
| flow_F2 | -9,312 (775) | 69 | 1.62M | 7.25 |
| flow_F3 | -10,338 (743) | 72 | 1.93M | 7.58 |
| racers r0-r2 | ~ -4.2k | 87-90 | 0.39M | 5.7-5.9 |
| balanced r3-r5 | ~ 0 | 51-52 | 1.32M | 4.5-4.6 |

Paired: new - pre_speed -165 (se 577, t -0.29): **noise, the speed work is neutral**. F2 - final -1.1k (t -2.0), F3 - final -2.1k
(t -3.7): about 20 % more notional per step for ~1-2k PnL each. final - prev_lf008 -2.9k (t -4.3) for 1.9x the notional (F1's price).

Caveats: this field holds five of our own near-clones, the known clone-crowd failure, so absolute PnL is negative for all of them and
is not a live forecast (the 400-interval solo / mixed6 runs remain the guide; 100 intervals also understate the flow budget).
Decision: **keep F1 (`3089_round7.py` = `kalp_r7_final.py`) as the final**. More flow (F2/F3) costs PnL without a rank gain here.

## E50 (2026-11-19): team bots in one shared arena (Kalp final, Raj kA_end, Sayeed), 300 synthetic + 300 holdout sessions

`round7/analysis/h2h_teammates.py`: the three team candidates plus the mixed6 crowd in the SAME sessions, `war` x4, R7 customer ids,
random call order, `version_on_trade` on. Synthetic = generator fitted on the train half (intervals 1-150) with train-half
accuracies; holdout = real intervals 151-289 replayed. Every bot gets the TRAIN roster as its prior (Sayeed's module ROSTER is
overwritten per instance). Reports: `round7/results/h2h_team/{synth,holdout}_report.md`.

| | Kalp final | Raj kA_end | Sayeed |
| --- | ---: | ---: | ---: |
| synth 300 x 400: PnL (se) | 31.0k (2.1k) | 31.8k (2.1k) | **107.4k (2.2k)** |
| synth: fills / notional | 1,141 / 3.94M | 1,142 / 3.97M | 4,699 / 11.54M |
| synth: penalties / breaches per session | 541 / 0.49 | 505 / 0.48 | 0 / 0 |
| holdout 300 x 139: PnL (se), losing sessions | −2.2k (0.4k), 58 % | −0.7k (0.4k), 54 % | **+17.9k (0.3k), 0 %** |

Sayeed first on PnL in 100 % (synth) / 96 % (holdout) of sessions. Per unit: impact per exchange unit 0.43-0.46 (Sayeed) vs 0.55
(final); edge given per customer fill 5.7-7.8 vs 18.7-21.1. Caveat: Raj's bot is a near-clone of the final (clone crowding).

## E51: why Sayeed's bot wins (attribution + ablations; `round7/analysis/sayeed_vs_kalp.py`, 30 x 400, seeds 81000, each alone in mixed6)

A recorder wraps each bot and tags every execution by callback (row-0 book / hedge limit / hedge market / close / customer fill);
each unit is split into impact or edge at execution, the move over 4 intervals and holding beyond (sums to PnL exactly).
Report: `round7/results/sayeed_vs_kalp/report.md`.

| variant | PnL | vs Sayeed (se) |
| --- | ---: | ---: |
| Kalp final | 75.6k | −51.1k (4.2k) |
| Sayeed | 126.7k | |
| Sayeed, book only up to Kalp-style targets | 32.8k | −93.9k (4.7k) |
| Sayeed, book gain without the fair-vs-screen gap | 36.7k | −90.0k (3.3k) |
| Sayeed, plain least-squares fair | 120.7k | −6.0k (2.2k) |
| Sayeed, no flow bonuses | 174.1k (310 fills) | +47.4k (3.2k) |
| Kalp final with fresh book lots every interval | 77.1k | +1.5k vs final (2.9k) |

The edge is the book: **fresh lots every interval while the remaining move beats the price at the SCREEN** (which includes our own
undecayed impact and rivals'). Both halves are needed; either alone collapses below Kalp's final. Sayeed's book captures 406k of
4-interval alpha for 198k impact (net 191k) vs Kalp's book + hedge trades 297k for 155k (net 130k). Flow: 5,400 fills for ~30k vs
1,900 for ~28k. Shared (both in the crowd): final 42.2k, Sayeed 116.6k (+74.4k). R6-table points: final 3,781, Sayeed 5,000.

## E52: kalp_sayeed_r7 = Sayeed + Kalp's features, each behind a switch (`round7/strategies/kalp_sayeed_r7.py`)

All switches off reproduces Sayeed's bot to the cent (4 seeds checked). Same 30 seeds, paired with Sayeed:

| Kalp feature | vs Sayeed (se) | note |
| --- | ---: | --- |
| mid-interval fade (fee + 5 bps, fade_k 0.5) | −4.0k (2.4k) | fade trades +22k but the row-0 book −22k and −338 fills: redundant with the screen-relative book |
| fade at fee + 2 bps | −1.1k (1.8k) | |
| book controller (bk_from 40) | −0.9k (2.5k) | never shrinks the book in this crowd |
| fade + controller | −4.1k (2.4k) | |

First fade run had a bug (`thr` array in the limit price; every fade call raised and was swallowed); fixed and rerun.
Kept, always on (no effect in the sim): limit repair (a position beyond 0.99 x its interval limit is traded back at once; the
organisers' pre-flight "hedge() beyond a position limit" now trades), caps 5 % tighter per breach from the 3rd, BLAS on one thread,
GC moved to the interval start. Pre-flight passes (249 through-fair warnings, as Sayeed's file).

## E53: paying penalties for flow (limit_mode "expected": interval limit on expected fills, worst case only vs 0.9 x max_risk)

R7 costs: ~100 bps of price per unit beyond an interval limit per checkpoint; ~500 bps + a breach beyond max_risk (halt at 10).

| variant (30 x 400, vs Sayeed) | PnL diff (se) | fills | notional | penalties |
| --- | ---: | ---: | ---: | ---: |
| cap_frac 1.0 (worst case) | −0.6k (2.5k) | −22 | +0.01M | 0 |
| expected fills | −7.8k (1.6k) | −62 | +0.53M | 3,530 |
| expected, fill prob x 1.5 | −3.0k (2.4k) | −84 | +0.52M | 2,494 |
| expected + cap 1.0 | −5.5k (2.0k) | +150 | +0.93M | 6,269 |

Rejected: ~37 PnL per extra fill vs ~9 through the flow budget; limit use only 56 % -> 58 %. Default stays "worst".

## E54: real-time head-to-head through the organisers' runner (`r7/r7_demo.py`, 100 intervals, 5 s each, + 2 example dealers)

Same rows (1-1014, seed 42), seats rotated so each bot sits once in slot 1 (the runner publishes to dealers in connection order):

| bot | slot 1 | slot 4 | slot 5 | mean | orders | first to the exchange | median lag |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| kalp_sayeed_r7 | +38.7k | +36.9k | +38.2k | **+37.9k** | 3,361 | 75-93 % of intervals | 0 ms |
| Kalp final | −16.5k | −6.1k | −8.6k | −10.4k | 5,539 | 4-9 % | 257-302 ms |
| Sayeed | −21.8k | −20.8k | −10.8k | −17.8k | 1,978 | 0 % | 462-524 ms |

No penalties, breaches or errors for any of them; rejected items are limit-priced book orders the price had moved past.
**Speed decides the race**: kalp_sayeed_r7 and Sayeed's bot are identical in the sim; the BLAS pin / GC (E48) put kalp_sayeed_r7
~0.5 s ahead of Sayeed's file, and its light on_market() ~0.26 s ahead of Kalp's final.
Held-out rows (start-row 1510 = intervals 151+, seed 7): kalp_sayeed_r7 **+58.5k** (4,777 orders, first in 85 %), Sayeed +2.7k
(first in 1 %, lag 490 ms), Kalp final +1.3k (first in 6 %, lag 281 ms); no penalties. The runner flagged 6 late messages for
kalp_sayeed_r7 ("calls may be too slow for 0.5-second updates"): the target of the speed work.

**Decision (2026-11-19): R7 final = kalp_sayeed_r7 with default settings** (`round7/final_submission/3089_round7.py`, docstring
without internal paths; code identical to `round7/strategies/kalp_sayeed_r7.py`). Pre-flight passed (249 through-fair warnings).
Previous final (Kalp F1) kept as `final_submission/candidates/3089_round7_prev_kalp_F1.py`.

## E55: eligibility under weaker customers (20 x 400, seeds 83000, each alone in mixed6)

| customers | Kalp final | kalp_sayeed_r7 | diff (se) |
| --- | ---: | ---: | ---: |
| uninformed (acc_mult 0) | −14.4k, 80 % losing | −8.8k, 70 % losing | +5.6k (4.6k) |
| half as informed (0.5) | +1.4k, P(100-session mean <= 0) 0.29 | +30.4k, P = 0.00 | +29.0k (3.7k) |

Both lose with uninformed customers (known cliff: ~15 intervals before the signal gate closes); kalp_sayeed_r7 loses less and is
far safer when customers are only half as informed.

## E56 (2026-11-19): speed work on kalp_sayeed_r7, identical outputs (tools: `round7/perf/`)

Recordings (`record.py`, crowd mixed6, `war` field): 100 intervals uniform RFQs and 40 intervals at 280 RFQs. Changes:
vectorised group-limit sums that add the members in their original order (bit-identical; the group weights 1.62, 2.41, ...
are not exact binary fractions, so a plain matrix product could change the last bit), the sequential limit passes of
quote() and the book on Python floats, Kalp's exact vectorised tick rounding (`round_quotes`), P(win) curves cached per
customer (dropped on a result or the per-interval forgetting), RFQ bookkeeping in one pass with customers as small ints
(scoring by bincount: integer counts, exact), GC moved from on_market() to the next hedge(), a vectorised fast path for
the limit repair, `np.fromiter` for prices and positions, constants precomputed.

| callback (replay, single-thread BLAS) | before | after |
| --- | ---: | ---: |
| on_market, 280 RFQs / uniform | 1.25 / 1.09 ms | 0.94 / 0.82 ms |
| quote, 280 RFQs / uniform | 1.61 / 1.03 ms | 0.82 / 0.60 ms |
| hedge | 0.09 ms | 0.04 ms |
| round trip through rfq.runner.Worker: on_market / quote (median) | 3.54 / 3.58 ms | 3.15 / 2.69 ms |

`replay.py`: 0 mismatches on both recordings (~28k calls). Memory: the bot's own allocations stay at ~0.75 MB from interval
50 to 399 of a 400-interval session; every per-interval container is bounded. The runner's floor (~1.4 ms per round trip,
pickling the 300-product market) and a few us per book trade it validates and encodes are now most of the time.

Real-time race, new vs pre-speed (identical strategies), seats swapped: A (rows 1-1014) new in slot 1 +31.3k, old −1.0k;
B (held-out rows, seed 7) old in slot 1 +55.3k, new +28.7k. The slot-1 bot is first to the exchange in 86-92 % of intervals
and the other lags ~240 ms whichever version it is: **seat order dominates, the 0.4 ms saved is not measurable as PnL** here.
Speed mattered in E54 because Sayeed's file was ~0.5 s slower (unpinned BLAS). Both sessions: 0 late messages, no penalties,
no errors. Decision: ship the faster version (identical outputs, more headroom); `final_submission/3089_round7.py` updated,
pre-flight passed. Pre-speed copy: `final_submission/candidates/kalp_sayeed_r7_pre_speed.py`.

## E57 (2026-11-19): speed builds of Harsh's and Kalp's bots, identical outputs

**Harsh (`round7/harsh/harsh_r7_v1_fast.py`, original untouched):** the E56 changes ported to his file (vectorised group sums in member
order, Python-float limit passes, exact vectorised tick rounding, P(win) cache dropped on every result of that customer, one-pass RFQ
bookkeeping, GC moved to hedge(), vectorised `_over()`, sdk import fallback). Gap trading (off) left as is.
`replay.py` on two recordings (Harsh's own): 0 mismatches; sim sessions with real `winner` names (mixed6 crowd, 2 seeds x 100 int):
identical PnL to 4 decimals, fills, notional, exchange units, flow budget and rival table. Memory flat at ~0.68 MB over 400 intervals.
Pre-flight passed (249 warnings, "beyond a position limit: 1 trades").

| callback, each bot in its own process (280 RFQs / uniform) | original | fast |
| --- | ---: | ---: |
| on_market | 1.30 / 1.17 ms | 0.94 / 0.87 ms |
| quote | 1.60 / 1.07 ms | 0.75 / 0.59 ms |
| hedge | 0.08 ms | 0.04 ms |

Timing note: a bot that calls `gc.disable()` changes the whole process, so replaying two such builds in one process mixes their
timings; time each in its own process.

**Kalp's F1 final:** no build. Its compute is already tight (E48): on_market 0.85 ms, quote 0.66, hedge 0.67 per update. The rest is
the hybrid fair's IRLS (path-dependent, a strategy change) and its traffic: ~2,300 small exchange batches per 100 intervals (fades and
book re-targets) against ~107 for the Sayeed-design bots, each costing the exchange a broadcast to every dealer.

## E58: real-time runner, four bots, seats rotated (held-out rows 1511+, seed 7, 100 intervals, + 2 example dealers)

| bot | S1 | S2 | S3 | S4 | mean | as race winner | behind the winner | fills behind |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| final (kalp_sayeed_r7) | +56.3k (slot 1) | +3.2k | +11.3k | −0.8k | 17.5k | 56.3k | 4.6k | 1,766 |
| harsh_r7_v1_fast | +8.0k | +55.1k (slot 1) | −3.2k | +9.8k | 17.4k | 55.1k | 4.9k | 2,155 |
| final + Kalp features (fade, bk 40) | +2.1k | +5.9k | +60.3k | +57.4k (slot 1) | 31.4k | 58.9k | 4.0k | 1,494 |
| Kalp F1 | −24.4k | −20.6k | −6.9k (slot 1) | −24.1k | −19.0k | never | | |

The first Sayeed-design bot in connection order wins the race (55-60k); the others make 4-5k. The "features" row's mean is seat luck
(it sat right after Kalp's slow bot, so it was effectively first twice). Seat for seat the three Sayeed-design bots tie; Harsh's wins
~20 % more fills when behind (his flow controller). Kalp's F1 loses in every seat, slot 1 included. No penalties or errors anywhere.

Paired diffs from Raj's 23-team arena (`round7/raj/results/arena23_main.json`, 12 x 400, seeds 93000), vs harsh: final −6.0k (se 2.9k),
−1,017 fills, −1.20M notional; Sayeed −11.2k (2.0k); final + Kalp features −25.1k (6.8k). Harsh's own final test (16 x 400, seeds
90000): Sayeed −5.5k (4.7k), −1,074 fills, −1.26M notional; held-out half +2.8k (2.2k) for harsh. **Kalp's features: rejected again.**

## E59: eligibility of Harsh's bot under weaker customers (as E55: 20 x 400, seeds 83000, each alone in mixed6, `war` x4)

| customers | final (kalp_sayeed_r7) | harsh_r7_v1_fast | harsh − final (se) |
| --- | ---: | ---: | ---: |
| uninformed (acc_mult 0) | −8.8k, 70 % losing, worst −34.9k | −11.7k, 85 % losing, worst −30.0k | −2.9k (2.7k) |
| half as informed (0.5) | +30.4k, fills 3,012, worst −22.3k | +27.3k, fills 3,552, worst −15.6k | −3.1k (3.1k) |

Same cliff profile: both lose with uninformed customers, both safe (P(100-session mean <= 0) = 0.00) at half informedness; Harsh
buys ~18 % more fills there. Caveat: this harness's stand-in rival field wins RFQs as one dealer (`__field__`), which Harsh's flow
controller counts as a single large rival, so it spends more on flow here than in a field of separate teams. E55's final result
reproduced exactly (−8.8k).

**Summary of E57-E59, Harsh vs the final:** PnL ties (23-team arenas +6.0k / −5.5k, holdout +2.8k, real time seat for seat, weak
customers −3k, all within ~2 se); flow +15-20 % fills and notional everywhere; points 1st in both 23-team arenas; clean live.

## E60 (2026-11-19): final head-to-head, Harsh fast vs kalp_sayeed_r7, and the switch to Harsh's bot

`round7/analysis/final_h2h.py`: both bots in the same 100 synthetic sessions x 400 intervals (full-history generator, RFQs 0-280,
the 12 R7 customers with their R7 accuracies, horizon 4, customers do not foresee events), random call order,
`version_on_trade` on, each bot with the customer prior it ships. Seeds 95000-95099. Latency = the round6 E44 model.

| run | harsh PnL (sd, worst) | final PnL (sd, worst) | harsh − final PnL (se, t) | fills diff | notional diff |
| --- | --- | --- | ---: | ---: | ---: |
| two bots only | 126.8k (34.9k, +30.6k) | 131.2k (42.0k, +16.6k) | −4.5k (1.7k, −2.6) | +1,180 | +3.14M |
| + crowd (mixed6, `war` x4) | 82.2k (34.3k, −4.4k) | 80.2k (36.8k, −38.1k) | +2.0k (1.6k, +1.3) | +1,603 (+49 %) | +3.88M (+43 %) |
| two bots, latency 0.3 / stale 0.2 | 127.8k (35.0k, +30.6k) | 140.4k (41.0k, +42.2k) | −12.6k (2.3k, −5.6) | +1,569 | +4.45M |

No losing sessions in the two-bot runs; 1 % in the crowd for both. No penalties, breaches or errors anywhere. With a crowd,
Harsh leads all three rankings over the 100 sessions (mean PnL, notional 1,283M vs 895M, orders 488k vs 328k). With only one
rival his flow controller chases that rival and pays more for flow (the PnL gap grows with latency). Still running when the
switch was made: two bots at latency 0.6 / 0.3, and the crowd at latency 0.3 / 0.2.

**Decision (user, 2026-11-19): R7 final = Harsh's bot, fast build** (`round7/final_submission/3089_round7.py` =
`round7/harsh/harsh_r7_v1_fast.py`, docstring without internal paths, code identical from `import math` on). Replay of both of
Harsh's recordings: 0 mismatches; pre-flight passed (249 warnings, "hedge() beyond a position limit: 1 trades"). Previous final
(kalp_sayeed_r7) kept as `final_submission/candidates/3089_round7_prev_kalp_sayeed.py`.

## E61 (2026-11-19): guideline ideas on Harsh's bot (the final), alone in the mixed6 crowd, `war` x4, 30 x 400, seeds 87000, paired

Script `round7/analysis/sayeed_vs_kalp.py` (variants `h_*`, `--cust-perm reverse` = the customers' true accuracies reversed vs the
bot's prior: smart become dumb). Results `round7/results/sayeed_vs_kalp/e61_{normal,reversed}.json`.

| idea | variant | PnL vs base (se, t) | fills | verdict |
| --- | --- | ---: | ---: | --- |
| 1 unwind via customers (quote inventory skew; base 6 bps) | 12 bps | +0.5k (2.8k, +0.2) | −39 | noise |
| | 20 bps | +0.5k (2.5k, +0.2); sd 30.7k vs 34.1k, worst +66.5k vs +72.9k | +32 | noise |
| 2 prior closer to 50/50 (base 600 RFQs) | 200, kit customers | **−10.2k (2.0k, −5.1)** | +71 | costs PnL |
| | 200, customers REVERSED | **+60.9k (5.4k, +11.2)**: 124.3k vs 63.4k | +1,811 | insurance |
| 3 the close (base: wind down over 4, book stops 2 before the end) | wind down over 3 | +0.1k (0.2k, +0.4) | +3 | nothing |
| | book stops 1 before the end | +0.1k (0.3k, +0.6) | −1 | nothing |
| | both | +0.3k (0.3k, +0.8) | +1 | nothing (Raj's +0.6k on Kalp's bot does not carry over) |

Base: 118.6k, sd 34.1k, worst +72.9k, 6,418 fills, 0 penalties. Idea 2 is an insurance trade: 200 costs ~10k (9 %) when the
live customers match the kit and gains ~61k if they are the reverse; break-even at ~14 % probability of a reversal. Evidence for
the kit customers holding live: in R6 the sim (kit roster) reproduced live PnL (101k vs 106k) and fills. Decision: **no change**.

## E62 (2026-11-19): E61 ideas 1 and 3 over many more sessions (kit customers only; run stopped at 407 of 500 planned)

Same set-up as E61 (Harsh's fast build alone in the mixed6 crowd, `war` x4, 400 intervals, paired) on fresh seeds 88000+;
`round7/results/sayeed_vs_kalp/e61_long.json`. Stopped by the user once skew 20 passed t +3. Interim t values: 100 sessions
skew 20 +1.5, close +1.8; 250: +2.2, +2.1; 405: +3.3, +3.8 (E61 itself, 30 sessions, had seen +0.5k and +0.3k).
(Table: see below, from the 407 saved sessions.)
407 complete sessions, seeds 88000-88406
| variant | PnL | sd | worst | vs base (se) | t | 95 % interval | ahead in | fills diff |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| h_base | 125.0k | 39.7k | +36.5k | | | | | |
| h_skew12 | 126.1k | 41.5k | +35.9k | +1.06k (0.70k) | +1.5 | -0.32k to +2.43k | 51% | -2 |
| h_skew20 | 127.4k | 41.1k | +37.6k | +2.34k (0.72k) | +3.3 | +0.93k to +3.75k | 58% | +36 |
| h_end3_stop1 | 125.3k | 39.6k | +35.2k | +0.31k (0.08k) | +3.8 | +0.15k to +0.47k | 56% | +2 |

**Decision (user, 2026-11-19, late evening): stop at 407 sessions; new bot `round7/strategies/kalp_harsh_r7.py` = Harsh's fast build
with `skew_bps` 20, `end_intervals` 3, `book_stop` 1 as defaults, and it is the R7 final** (`final_submission/3089_round7.py`,
docstring without internal paths, code identical from `import math` on). Check: a full 400-interval crowd session gives identical
results to `harsh_r7_v1_fast.py` with those three parameters (PnL to 4 decimals, fills, notional, exchange units). Pre-flight passed
(233 through-fair warnings, was 249: the stronger skew quotes some RFQs less aggressively). Not tested: skew 20 and the close
changes together (measured separately; different mechanisms, expected to add). Previous final (Harsh fast) kept as
`final_submission/candidates/3089_round7_prev_harsh_fast.py`.

## E63 (2026-11-19): the combination kalp_harsh_r7, 100 paired sessions on fresh seeds (89000-89099; mixed6 crowd, `war` x4, 400 int)

`round7/results/sayeed_vs_kalp/e63_combo.json`. Bots alone in the crowd, paired: Harsh fast (base), skew 20 alone, kalp_harsh_r7.

| bot | PnL | sd | median | worst | fills | notional | penalties |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Harsh fast | 121.5k | 44.7k | 115.8k | +5.0k | 6,363 | 15.88M | 0 |
| skew 20 alone | 122.3k | 43.3k | 119.8k | +19.8k | 6,451 | 15.94M | 0 |
| kalp_harsh_r7 | 122.4k | 43.4k | 120.3k | +20.5k | 6,453 | 15.96M | 0 |

Paired: skew 20 − base +0.85k (se 1.47k, t +0.6); kalp_harsh_r7 − base **+0.93k (1.47k, t +0.6)**, 51 % of sessions;
kalp_harsh_r7 − skew 20 alone +0.08k (0.18k, t +0.4). No interaction (the close changes add ~0 to skew 20 as expected: +0.08k vs
+0.31k measured alone, within noise). 100 sessions cannot confirm a ~2k gain (se 1.5k); this run's +0.9k is consistent with E62's
+2.3k (diff 1.5k, one se). Pooled with E62 (inverse variance): skew 20 +2.05k, se 0.65k, t +3.2. Decision: keep kalp_harsh_r7.

## E64 (2026-11-19): speed build of the final, `round7/strategies/kalp_harsh_r7_fast.py` (same decisions as kalp_harsh_r7)

New copy of the final with every callback rewritten for speed and the strategy untouched. Defaults give identical outputs:
every `on_market()` / `hedge()` output equal, and the same quotes live at the exchange after every `quote()`.

**Tests (all 0 mismatches).** New tools in `round7/perf/`:
- `ab.py`: interleaved per-call A/B timing.
- `liveshape.py`: live-shaped variants of a recording (wall clock, `price_before` / `price_after` fills, duplicate and unknown
  products in acks, repeated markets, breach counts, empty RFQ lists).
- `difftest.py`: random perturbations applied identically to both bots (thinned RFQ lists, nothing worth quoting, positions
  beyond limits, no `pnl`, reordered positions and prices).

Checks, all passed:
- Replay into the fast build of 5 recordings of kalp_harsh_r7 (`out/perf_khf/`): mixed6 `war` uniform 100 int, 280 RFQs 40 int,
  `book_chunks` 3, `gap_k` 0.5, flowbuy6 informed.
- 2 live-shaped variants (`--vs-first` against the original).
- 9 perturbed differential runs.
- Solo sim (8 x 100 int): paired difference exactly 0.
- Crowded arena at the live length (`arena_pair`, mixed6, `war` x4, 8 x 400 int): PnL 130,710 both; fills, notional, edge,
  fees, impact, exchange units and the crowd's PnL identical.
- Pre-flight passed, with the same 233 through-fair warnings as the original (as a set; listing order differs).
- Real-time demo (`r7_demo.py --rfq-mode max`, 12 intervals): clean, 0 late messages, 3 stale updates skipped (original in the
  same setting: 6; one run each).

**Bot compute** (`ab.py`, one process, interleaved, min of 5; ms per call, mean):

| callback | 280 RFQs: original | fast | uniform RFQs: original | fast |
| --- | ---: | ---: | ---: | ---: |
| on_market | 0.889 | **0.588** | 0.874 | **0.566** |
| quote | 0.754 | **0.521** | 0.595 | **0.427** |
| hedge | 0.038 | 0.019 | 0.037 | 0.018 |
| on_customer_result | 0.005 | 0.001 | 0.005 | 0.002 |

**Round trips through `rfq.runner.Worker`** (BLAS pinned, medians of two runs in alternating order):

| callback | original | fast |
| --- | ---: | ---: |
| on_market | 2.95 / 2.99 ms | **2.71 / 2.58 ms** |
| quote | 2.60 / 2.72 ms | **2.25 / 2.15 ms** |
| on_customer_result | 66 / 70 us | 58 / 53 us |

quote saves more per round trip than in compute because its output is smaller (202 entries per call instead of 280).

**What changed:**
- **on_market.**
  - Work nothing reads before the trades leave waits for the next callback: M for quote(), the quote reset, rival forgetting,
    clean-up.
  - The book's sequential pass runs only over grouped products (about 70 of 236 wanted); the rest is one vectorised step.
  - The fit's design matrix and the sensitivities are written only at W's 1,286 non-zeros into preallocated arrays.
  - LAPACK's solver is called without `np.linalg.solve`'s Python checks (same gufunc and error object, self-tested, falls back
    on other numpy versions). The fit's unused last re-weighting is skipped.
  - Group sums are one 2-D step (an axis-0 sum is strictly sequential, so the result is the Python sum's).
  - The gate's `np.clip` on a float is replaced by an exact Python equivalent.
- **quote.**
  - The interval's RFQs are parsed once, reused while the order-id tuple matches. The expected move per RFQ and its P(win) rows
    are kept until the signal or a rival record changes.
  - The limit pass is one tight Python loop over the candidates.
  - Only quotes that changed are sent, and None only to withdraw one of ours. RFQs a call does not list are left alone. After a
    repeated market in one interval (start, reconnect) everything is resent.
  - Rival-learner records are built once per interval, from the last quote.
- **hedge / on_ack / on_customer_result.**
  - Precomputed thresholds. The closing trim checks all groups at once.
  - Live fills are read in one pass and applied vectorised.
  - Plain-Python bin index instead of numpy scalar clipping.

**Tried and dropped:**
- **Slack-group routing.** Groups that cannot bind skip the sequential pass (about 70 % of grouped RFQs). Exact, but the bound
  costs as much as it saves (+2 % on_market). A vectorised per-product acceptance in quote was slower than the loop (80 us
  against about 50 us): at 200 elements each numpy call costs about 1 us.
- **Sparse per-RFQ signal sum** (bincount over non-zeros). Exact up to the sign of zero, but 2 % slower.
- **syrk for the normal matrix.** Not exact, and no faster with this OpenBLAS (40.1 against 39.8 us). The fit's 3 x (gemm
  39.5 + solve 17.8 us) is the floor.

**Where the on_market round trip goes:**
- Pickling the 129 KB market into the worker: about 0.88 ms, the same for every bot.
- Our compute: 0.59 ms.
- The worker's NaN walk and JSON check of our ~200 book orders: 0.47 ms, plus the runner's own encode, about 0.2 ms. That is
  about 3.4 us per book order for the whole batch.

**Opt-in, off by default (changes outputs):**
- `limit_sig=6` rounds book limit prices to 6 significant digits, buys down and sells up, so a limit never gets worse. The
  change is at most 1e-5 (0.1 bp).
- Short floats JSON-encode faster: about 40 us per encode, twice per interval.
- Arena (same 8 x 400): 127,958 against 130,710, diff −2.8k (se 4.0k). The tiny change makes sessions diverge; the sim has no
  latency benefit to show.

**Strategy questions left to the team:**
- Fewer book orders (dropping the least profitable ones): saves about 3.4 us each on the batch's arrival.
- Splitting the batch (the top orders from on_market, the rest from a later callback).
