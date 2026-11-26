# raj_r8: Round 8 bot (branch `raj_r8`)

Research first: `round8/RESEARCH.md` (what changed from R7, customers, events, the R7 lessons).

## Is raj_v3 the best? Real-time evidence (2026-11-26)

raj_v3 = `round8/final_submission/3089_round8.py` (`kalp_r8`'s `round8/strategies/raj_r8_v3.py` is byte-identical).
Kalp's real-time backtester (`round8/backtest/` on `kalp_r8`: the kit's exchange and runner, one runner per bot, real 5 s
intervals, real latency) is now the team's only ranking tool. Our fast simulator, even with the latency model, ranked these bots
the wrong way round: there best_r8 led v3 (section below). In real time:

| test (kalp_r8 `round8/experiments_log.md`) | raj_v3 | rivals (paired diff vs raj_v3) |
| --- | --- | --- |
| E14, 100 sessions | **1st on points (5,000), P(1st) 0.91**, 261.4k, 8,542 orders | best_r8_qa3 256.8k / 7,734 orders; best_r8 256.8k (−4.6k) / 7,009; harsh_v1 245.6k (−15.8k, t −5.0) / 7,292 |
| E17, 57 sessions | **1st on points (4,206), P(1st) 0.94**, 202.3k, 5,785 orders | best_r8 184.0k, best_r8_qa3 182.7k, harsh_v1 179.6k (~−18k to −23k); L2c cut +21.4k PnL but −1,679 orders, lower points |
| E12 (quiet machine) / E12b (loaded) | 232.4k / 236.1k | harsh_v1 +7.4k (t +0.8) / −55.6k (t −4.2) |

Why: harsh_v1 / best_r8 trade inside the interval (~130-160k exchange orders a session vs ~50k). Those trades need speed:
with real latency they arrive after the rivals' impact and eat limit room (base-product position at customer fills 0.80 of the
limit vs 0.37 for raj_v3), so raj_v3 also wins more customer orders. Harsh's new `harsh_r8_v2` (branch `harsh_r8`) is raj_v3 +
flow budget x1.3; its deciding real-time test (E19) had not run yet.

**Our own real-time run (this branch, `round8/results/rt_raj/`).** Harsh's E19 field (raj_v3 = the submission file, harsh_v2,
v2_f16, v2_qpos, v2_qa3, R_qa2_L2c, R_L2c20, best_r8_qa3, harsh_v1, 6 crowd, 8 impact dealers), live R7 impact cap
[0.002, 0.010], kit half-lives, fresh seeds 950000.. (not E19's 940000..). Run natively on this 4-CPU container
(`--native --cpuset 0,1,2,3 --cpus 4`, Python 3.12.3): the live job has 6 CPUs, so every bot's reaction is ~2.5x slower than on
Kalp's workstation (raj_v3 p50 377 ms). One session at a time, 34 min each.

12 sessions, all healthy (tick lateness p50 31-35 ms, p99 <= 151 ms; no stops, halts, breaches or penalties; ~150 late /
rejected messages per bot per session from the 4-CPU machine, the same for every bot). raj_v3: 201.0k, 4,543 orders, 18.8M
notional, worst session 100.5k, no losing session. Paired vs raj_v3 (`round8/results/rt_raj/pairs.md`, `report.txt`):

| bot | PnL diff (se, t) | ahead | orders | notional | worst session | live-like points vs raj_v3 | arena points |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| raj_v3 | 201.0k | | 4,543 | 18.8M | 100.5k | 3,691 | 3,790 (4th) |
| best_r8_qa3 | **−49.2k (7.4k, t −6.7)** | 0/12 | −782 | −3.2M | 55.4k | −570 | 2,424 |
| harsh_v1 | **−52.9k (6.8k, t −7.8)** | 0/12 | −821 | −2.5M | 43.9k | −521 | 2,292 |
| harsh_v2 (flow x1.3) | −19.1k (7.9k, t −2.4) | 4/12 | +179 | +1.0M | 83.8k | −53 | 3,353 |
| v2_f16 (flow x1.6) | −13.8k (7.9k, t −1.7) | 5/12 | +485 | +2.6M | 101.2k | +17 | 3,819 |
| v2_qpos (agreeing-side boost 3) | −8.6k (6.2k, t −1.4) | 5/12 | **+840 (t +4.6)** | **+3.6M (t +4.8)** | 105.5k | **+78** | **4,206 (1st)** |
| v2_qa3 | −4.1k (8.9k) | 5/12 | +375 | +0.8M | 77.8k | +58 | 3,878 |
| R_qa2_L2c | +42.7k (14.8k, t +2.9) | 7/12 | −1,508 | −5.7M | 91.4k | −174 | 3,223 |
| R_L2c20 | +22.7k (11.6k, t +2.0) | 8/12 | −984 | −3.7M | 113.5k | −107 | 3,292 |

("Live-like points": Harsh's `live_points.py`, our R7 live row x each bot's ratios, other teams x1-3. "Arena points": PS
points inside this 23-bot field, where 7 raj_v3 variants split the flow.)

**Verdict.**
1. raj_v3 is the right base. In real time it beats Kalp's best_r8 family and Harsh's harsh_v1 by ~50k a session (t −6.7 /
   −7.8, ahead in all 12 sessions) and wins ~800 more orders. That is the third independent real-time test that says so (E14 100
   sessions, E17 57, this run 12 on a different machine and seeds).
2. Nothing beats raj_v3 clearly on live-like points. The PnL-for-flow trades cancel out:
   - the L2c cuts (+23k to +43k PnL, −22 % to −33 % orders) score lower;
   - Harsh's flow budget x1.3 (harsh_v2) costs 19k (t −2.4) for only +4 % orders here, also lower (−53);
   - the best is v2_qpos: +18.5 % orders and +19 % notional for −4 % PnL (t −1.4); +78 live-like points (2 % of raj_v3's
     3,691) and 1st in this arena. That is a possible small upgrade, not a decisive one: 12 sessions, and the PnL cost is
     not yet resolved from zero.
3. Recommendation: keep raj_v3 as the submission. If the team wants more flow, v2_qpos is the variant to confirm on Kalp's
   workstation (100 sessions, 6 CPUs); harsh_v2's x1.3 budget did not pay here.

## Trying to beat best_r8 (2026-11-25, `round8/beat/`)

Stage 1 (tuning, training generator, latency 0.5 / stale 0.3, balanced seats, 8 x 400, seeds 70000), paired vs best_r8
(391.0k): wider flow budget (lf 0.3-0.8) −26.9k (se 7.7k) for +1,134 fills; flow / order bonus 9 +4.8k (6.3k); q_alpha 1.5
−2.3k (9.7k) for +756 fills / +2.1M notional; gap_k 0.25 −2.4k, 0.6 −7.4k; gap margin 5 bps −4.0k; book gamma 1.75 +3.0k
(14.5k). No lever beats best_r8 on PnL: its defaults sit at a local optimum.
Stage 2 (unseen data, same latency), paired vs best_r8: q_alpha 1.5 + gamma 1.75: held-out half −1.9k (4.9k, +209 fills,
+0.5M), fresh seeds −10.6k (7.1k, +324 fills, +1.8M); q_alpha 1.75: +2.1k (7.5k) / −14.6k (9.6k).
Verdict: parameter tuning does not beat best_r8; q_alpha 1.5 + gamma 1.75 is a flow-leaning variant (~−2.5 % PnL, +3-5 %
flow), only worth it if the volume / orders ranks are the close ones. **best_r8 is the strongest bot we have**, pending
Kalp's real-time E14.

## Teammates' new bots vs our v3 (2026-11-25)

New on `kalp_r8`: `harsh_r8_v1` (Harsh: our v3 + intra-interval trades against the clean fair, `gap_k` 0.4, + a message-rate
guard) and `best_r8` (Kalp: harsh_r8_v1 + `q_alpha` 2.0, the expected move weighted twice in quotes). Copies in
`round8/teammates_r8/` (their `raj_r8_v3.py` is byte-identical to our submission). Same unseen-data sessions as v3's
confirmation (live-like open), paired with v3:

| test | v3 | harsh_r8_v1 | best_r8 | v3 + q_alpha 2 |
| --- | ---: | ---: | ---: | ---: |
| fresh seeds, balanced seats (12 x 400) | 356.4k | +95.7k (se 11.2k, 12/12) | **+126.2k (10.3k, 12/12)** | +25.3k (7.8k) |
| real held-out half (8 x 139) | 104.4k | +40.7k (5.6k, 8/8) | **+47.3k (4.2k, 8/8)** | +4.3k (2.3k) |
| always last (8 x 400) | 202.5k | +104.7k (6.1k, 8/8) | **+127.7k (7.9k, 8/8)** | +17.7k (4.2k) |
| **latency 0.5 / stale 0.3**, held-out half | 110.9k | +6.2k (7.2k) | +13.4k (5.5k, 7/8) | |
| **latency 0.5 / stale 0.3**, fresh seeds (6 x 400) | 344.0k | +15.5k (17.4k) | +56.7k (15.1k, 5/6) | |

Flow: best_r8 has ~5-15 % fewer fills and notional than v3 (q_alpha); harsh_r8_v1 about the same as v3.
- With no latency the intra-interval trades are a large gain (they collect rivals' impact instead of paying it). With late /
  rejected batches (the round6 latency model, all bots) harsh_r8_v1's edge shrinks to noise; best_r8 stays ahead on PnL.
- Kalp's real-time backtester (models real latency): E12 harsh_r8_v1 vs v3 a tie; E12b (loaded machine) v3 ahead by 55.6k;
  best_r8 not yet run there: **E14 (100 real-time sessions) decides**.
- Verdict: in our simulator we are no longer the best: best_r8 beats v3 on PnL in every setting, at somewhat less flow.

## FINAL STATUS (2026-11-24, all open items finished): submission = v3

**`round8/final_submission/3089_round8.py` = v3** (built by `round8/freeze_r8_v3.py` from `round8/raj/raj_r8_v3_dev.py`):
v2 (fast build; same decisions as Harsh's lineage, verified) + the impact agent's **rival-impact tracker** (`rival_track`,
`gap_split`, with the review's ack fix and `rival_margin` 0.15 s) + the signal agent's **bridge** (each RFQ's remaining
move conditioned on its product's move since the RFQ). v2 kept as `final_submission/candidates/3089_round8_v2.py`
(Harsh's lineage) and `candidates/3089_round8_v2_fastbuild.py`.

### Why: the live open (found by the impact agent, confirmed in the organisers' runner)

Live, `rfq/runner.py` `accept_market()` calls every dealer's `on_market()` with the market event's own prices (the
interval boundary); rivals' book batches reach us afterwards as separate impact-only `prices` events. Our simulator let a
later seat's `on_market()` already see earlier seats' book trades. `round8/agents/impact/bench_x.py` with
`"live_open": true` restores the live semantics. Under it v2's fair absorbs ~2/3 of the rivals' pushes, so its book
over-buys into screens about to revert, and from late seats it collapses (always last: 23.7k). The tracker attributes
price updates without a clock move to impact (ours from the acks, the rest rivals'), decays it with each product's
half-life and removes it before the fit (fair error 37 -> 13 bps in the agent's diagnostics).

### Confirmation on data never used for tuning (PnL per session, paired, same sessions)

| test | v2 | v2 + tracker | v2 + bridge | **v3 (tracker + bridge)** |
| --- | ---: | ---: | ---: | ---: |
| fresh seeds, balanced seats, live open (12 x 400) | 139.8k | 306.1k (+166.2k, se 13.4k, 12/12) | 188.7k (+48.9k, 4.9k, 12/12) | **356.4k** (+50.3k vs tracker, 11.2k, 12/12) |
| real held-out half, live open (8 x 139) | 47.1k | 91.5k (+44.4k, 6.2k, 8/8) | 58.0k (+10.9k, 1.3k, 8/8) | **104.4k** (+12.9k vs tracker, 4.2k, 7/8) |
| fresh seeds, always last, live open (8 x 400) | 23.7k | 162.9k (+139.2k, 9.2k, 8/8) | | **202.5k** (+39.6k vs tracker, 6.7k, 8/8) |
| uninformed customers, live open (6 x 400, train gen.) | −26.2k | +9.6k (+35.8k, 11.3k, 6/6) | | **+9.3k** (−0.3k vs tracker, 2.2k) |
| fresh seeds, balanced seats, old (default) open (12 x 400) | 195.8k | 206.1k (+10.4k, 7.0k) | 217.2k (+21.5k, 3.3k, 12/12) | |

v3 is 1st on PnL, volume and orders in every informed test; no penalties, no breaches, no losing session in the informed
tests. Files: `round8/results/f1_* .. f5_*` (single features), `g1_* .. g5_*` (combination), `run_finish*.sh`.

### Checks of the shipped file

- Merge exact: switches off = v2; tracker only = the agent's bot; bridge only = the agent's bot (identical PnL).
- Review of the tracker and bridge (one reviewer, read-only): no crash / timeout / breach path; bridge clean. Applied:
  only trade acks end an in-flight batch; `rival_margin` 0.15 s (tolerates our clock lagging the exchange). Not applied:
  an optional same-version shortcut (not convinced it is right for every ack ordering).
- Live path: the agent's live-path tests pass on the shipped code (`round8/raj/test_live_path_v3.py`); in the
  organisers' real-time runner the tracker calibrated its clock offset (~0.02 s), counted 10 clock moves per interval and
  attributed the example dealers' trades (mean |Rv| ~2 bps), 0 errors.
- Live-shaped and two perturbed recordings: 0 exceptions; timing on_market p99 ~1 ms, quote ~0.6 ms.
- Pre-flight passed (255 through-fair warnings, as v2); real-time demo at 320 RFQs / interval: whole session, 0 late
  messages, 0 penalties. Compiles on Python 3.13.

### Agents' other leads, closed

- Signal agent: `cust_lag` (+2.7k, fewer fills) and `cust_mix` (insurance against changed customers) are in the file,
  switched off; the bridge carries the measured gain.
- Book agent: `adapt` / `slip1` were tuned on v2 to cut its exchange impact cost; the tracker removes most of that cost
  (397k -> 11k a session on fresh seeds), so they were not carried into v3.

## BASELINE (frozen 2026-11-23; v2 = book gamma 2.0, see below): `round8/final_submission/3089_round8.py`

A balanced starting point that keeps the best of every team R7 bot and is robust to where we sit in the exchange race.
Built by `python round8/freeze_r8.py` from `round8/raj/raj_r8_fast.py` (code identical, five defaults set; checked: same
results as the dev file in the R8 arena). Organisers' pre-flight passed (255 through-fair warnings, by design, as R7);
real-time demo at 320 RFQs / interval under full CPU load: no timeouts, no late messages, 0 penalties.

| Part | From | R8 setting |
| --- | --- | --- |
| Architecture: robust fair from 300 screens, RFQ signal on the 50 legs, screen-priced book, budgeted flow | Sayeed (R7) | horizon **6**, R8 rules, train-half roster / vols (`port_r8.py`) |
| Rival-aware flow budget, book inventory skew, interval-limit safety | Harsh v1 (R7) | unchanged |
| Ratio signal gate (share of the predicted move still earned from our price) | Harsh v2 (R7) | `gate_mode="ratio"` |
| Fast build, BLAS pin, GC, quote skew 20, close over 3 intervals, book stops 1 before the end | Kalp (R7 final) | unchanged |
| Book: gap weight, inventory skew, limit share, cap | Akshit (claude_r7) | `gap_w` 1.5, `book_skew_bps` 20, `book_lim` 0.8, `cap_frac` 0.99 |
| **Gate floor 0.5, scaled by the signal's information** | new (R8) | `gate_floor` 0.5, `floor_info` True |

Evidence (r6like 23-team field, train-half generator, 8 x 400 per test, paired on the same sessions; "C1" = the same bot
without the floor, on Harsh's build with retry):

| race order | R7 final | gate off | t-gate | C1 (ratio gate) | + floor 0.5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| random every row (bench 1/2) | 160k | 223k* | 201k | 208k | |
| fixed per session, live-like (bench 5) | 112k | 96k | 105k | 127k | **138k** (+10.8k, se 4.4k) |
| ours always last (bench 6) | 89k | 57k | 69k | 90k | **102k** (+12.4k, se 4.9k) |
| balanced seats 1..23 (bench 7, fast build) | | | | 171k | 175k (floor) / 172k (floor + info: +157 fills, +1.2M notional) |

\* bhavay_v2 (gate off, without the quote skew / close change). No penalties or breaches anywhere; the baseline was never
negative in a session. Gate off wins only when the order is reshuffled every row; when the order is fixed for a session
(how the live broadcast race works) it loses 32k and has losing sessions.

Still running / to do (append results here): balanced-seat knobs (retry, roster band, book gamma 1.2 / 2.0, book skew 15),
uninformed customers (acc_mult 0: the floor must die with the information), confirmation on data never used for tuning
(fresh seeds of the full-history generator, the real held-out half), `sayclone` field, other customer-limit ranges.

### Bench 7: settings with balanced seats (session order, our seat spread 1..23; fast build; `b7_knobs_bal`)

Paired vs F1 (= the baseline without the floor, 171.2k, never negative):

| change | PnL diff (se) | ahead | fills | notional |
|---|---:|---:|---:|---:|
| gate floor 0.5 | +4.2k (5.1k) | 5/8 | −230 | −0.18M |
| gate floor 0.7 | +2.0k (4.9k) | 7/8 | −354 | −0.43M |
| **gate floor 0.5, information-aware (baseline)** | +1.0k (3.4k) | 4/8 | +157 | +1.17M |
| retry of missed book lots (Harsh's build) | +2.3k (3.0k) | 5/8 | −182 | −0.44M |
| roster band 0.03 (biased against here: this generator's truth IS the train roster) | −2.5k (3.7k) | 3/8 | −119 | +0.26M |
| book gamma 1.2 (bigger book) | −6.1k (3.7k) | 3/8 | −399 | −1.10M |
| book gamma 2.0 (smaller book) | +9.3k (7.3k) | 5/8 | +261 | +1.24M |
| book skew 15 | +1.6k (3.9k) | 5/8 | −298 | +0.94M |

None is significant alone; book size has a monotone trend (bigger worse, smaller better: impact lasts 1.5x longer in R8),
so gamma 2.0 goes into the unseen-data confirmation next to the baseline.

### Bench 8: uninformed customers (every customer at 0.5: `acc_mult` 0; `b8_uninformed`)

| variant | PnL | vs no floor (se) | losing sessions |
|---|---:|---:|---:|
| no floor (F1) | −6.8k | | 7/8 |
| plain floor 0.5 | −38.4k | −31.6k (7.8k) | 8/8 |
| **baseline (floor 0.5, information-aware)** | −12.8k | −5.9k (2.7k) | 7/8 |
| R7 final (ported) | −42.6k | −35.7k (7.2k) | 8/8 |

A plain floor is dangerous if live customers carry no information; the information-aware floor costs 6k there, the
R7 final would lose 43k. Every R6/R7 history matched live customers, so this is the unlikely case. Option `floor_z`
(floor on the confident part of the information estimate) is in the confirmation queue; the ratio gate itself also
closes slowly (gate 0.45 at interval 50, 0.25 at 100 with no information).

### Confirmation 1: fresh seeds, full-history generator, balanced seats (never used for tuning; `c1_fresh`, 12 x 400)

| variant | PnL | vs baseline (se) | fills | notional | ranks (PnL / vol / ord) |
|---|---:|---:|---:|---:|---|
| **baseline** | **195.8k** | | 6,021 | 22.3M | 1 / 1 / 1 (5,000 points; bootstrap 4,664) |
| no floor | 194.6k | −1.2k (3.2k) | 5,948 | 22.3M | 1 / 1 / 1 |
| R7 final (ported) | 155.5k | **−40.3k (10.2k)** | 5,575 | 22.1M | 2 / 1 / 1; one losing session |
| harsh_v2 (ported) | 195.6k | −0.2k (3.4k) | 6,128 | 23.1M | 1 / 1 / 1 |
| book gamma 2.0 | 196.5k | +0.8k (4.6k) | 5,719 | 21.6M | 1 / 1 / 1 |
| floor_z 1 | 193.2k | −2.6k (1.9k) | 5,914 | 21.8M | 1 / 1 / 1 |

The baseline holds on unseen data, never negative, no penalties. Gamma 2.0's balanced-seat gain did not carry over
(+0.8k, fewer fills): not adopted. With balanced seats the ratio-gate bots tie; the floor's value is when we sit late.

### Confirmation 2: the real held-out half (intervals 151-300 replayed, 139 intervals, balanced seats; `c2_holdout`)

| variant | PnL | vs baseline (se) | fills | ranks (PnL / vol / ord) |
|---|---:|---:|---:|---|
| **baseline** | **65.4k** | | 1,993 | 1 / 1 / 1 (5,000) |
| no floor | 67.8k | +2.4k (0.9k) | 1,773 | 1 / 2 / 2 (4,787) |
| R7 final (ported) | 48.7k | **−16.8k (3.0k)** | 1,444 | 5 / 3 / 2 (3,892) |
| harsh_v2 (ported) | 67.3k | +1.8k (1.3k) | 1,773 | 1 / 1 / 1 |
| book gamma 2.0 | 68.8k | +3.4k (2.9k) | 2,026 | 1 / 1 / 1 |
| floor_z 1 | 68.1k | +2.7k (1.3k) | 1,924 | 1 / 1 / 1 |

On the real path with balanced seats the floor costs ~2k of PnL and buys flow (+220 fills: the baseline keeps 1st on
volume and orders); its value is when we sit late in the race (+10.8k / +12.4k, benches 5-6). Baseline kept. Every
ratio-gate bot beats the R7 final on unseen data (−40k fresh seeds, −17k held-out half).

### Stress: every book rival a Sayeed-design bot (`sayclone`: 10 screen-priced books in 23; fresh seeds, balanced seats; `c3_sayclone`)

| variant | PnL | vs baseline (se) | fills | ranks (PnL / vol / ord) |
|---|---:|---:|---:|---|
| **baseline** | **131.3k** | | 4,400 | 2 / 3 / 2 (4,473); 1 losing session of 8 |
| no floor | 130.4k | −0.9k (3.0k) | 4,243 | 2 / 3 / 2 |
| book gamma 2.0 | 132.3k | +1.0k (8.5k) | 4,403 | 2 / 2 / 2 |
| floor_z 1 | 132.8k | +1.5k (1.6k) | 4,399 | 2 / 3 / 2 |

A field that copied our design costs ~65k a session and the top rank; the floor does not make it worse.

### Stress: customers' hidden limits 1-10 bps instead of the demo's 3-25 (the bot assumes 3-25; `c4_limits`)

| variant | PnL | vs baseline (se) | fills | notional | ranks (PnL / vol / ord) |
|---|---:|---:|---:|---:|---|
| **baseline** | **165.5k** | | 5,361 | 19.0M | 2 / 1 / 1 (4,371); 1 losing session of 8 |
| no floor | 163.9k | −1.6k (2.2k) | 5,492 | 19.4M | 2 / 1 / 1 |
| book gamma 2.0 | 170.0k | +4.5k (7.3k) | 5,657 | 19.8M | 2 / 1 / 1 |
| floor_z 1 | 167.4k | +1.9k (1.9k) | 5,518 | 19.4M | 2 / 1 / 1 |

A wrong guess of the customers' limits does not cost the flow rankings.

### Summary of the open options (none significant on its own; candidates for a v2)

| option | balanced seats | fresh seeds | held-out half | sayclone | tighter limits | uninformed |
|---|---:|---:|---:|---:|---:|---:|
| book gamma 2.0 | +9.3k | +0.8k | +3.4k | +1.0k | +4.5k | (b9) |
| floor_z 1 | | −2.6k | +2.7k | +1.5k | +1.9k | (b9) |
| no floor | −1.0k | −1.2k | +2.4k | −0.9k | −1.6k | +5.9k |

Gamma 2.0 is ahead in every test (never significantly): the first change to try for a v2, with more sessions.

### Bench 9: uninformed customers, open options (`b9_uninformed2`; acc_mult 0, r8train, 8 x 400)

| variant | PnL | vs baseline v1 (se) | ahead |
|---|---:|---:|---:|
| baseline v1 (gamma 1.5) | −12.8k | | |
| floor_z 1 | −10.2k | +2.6k (2.1k) | 5/8 |
| **book gamma 2.0** | **−3.2k** | **+9.5k (3.1k)** | **8/8** |
| no floor | −6.8k | +5.9k (2.7k) | 6/8 |

## v2 (2026-11-23): book gamma 2.0

Gamma 2.0 (half the size a lone trader would take) was ahead in all six tests (balanced seats +9.3k, fresh seeds +0.8k,
held-out half +3.4k, sayclone +1.0k, tighter limits +4.5k, uninformed +9.5k with se 3.1k), consistent with R8's
longer-lasting impact. `round8/final_submission/3089_round8.py` is now v2 (pre-flight passed); v1 kept as
`round8/final_submission/candidates/3089_round8_v1_gamma1.5.py`.

## Submission file: Harsh's lineage (2026-11-23)

`round8/final_submission/3089_round8.py` is now built by `round8/freeze_r8.py` from `round8/raj/raj_r8.py` (Harsh's R7
lineage + the R8 switches, retry off), not from the fast build: its code is **111 lines** away from the R7 final that ran
live (`round7/final_submission/3089_round7.py`), against 823 for Kalp's speed build (never submitted live).
The fast-build v2 is kept as `round8/final_submission/candidates/3089_round8_v2_fastbuild.py`.

Checks that the two are the same bot:
- arena (always last; uninformed customers): identical PnL, fills, notional.
- call by call (`round8/perf_record8.py` records a 100-interval crowded R8 session with live shapes; `round8/difftest8.py`
  compares two bots ignoring trade order inside a batch): plain recording, the live-shaped variant
  (`round7/perf/liveshape.py`: closes_at clock path, re-sent markets, odd acks, missing fields, breach count near the halt,
  empty quote calls) and two random perturbation sets (`round7/perf/difftest.perturb`: thinned RFQs, positions reordered
  or missing, prices reordered, no pnl, products beyond their interval limit): **0 differences** beyond the order of the
  book trades and last-digit floats in limit prices (np.exp vs math.exp), **0 exceptions** inside either bot, ~18.8k
  calls each.
- speed (replay, best of 3, live-shaped): on_market 1.11 ms (fast build 0.77), quote 0.88 ms (0.61). Real-time runs in R7
  showed the exchange race decided by connection order (~240 ms between seats), so 0.3 ms does not matter.
- pre-flight passed; real-time demo at 320 RFQs / interval under full CPU load: whole session, 0 late messages, 0 penalties.

### v2 vs v1, our seat always last, fresh seeds (`c5_last_fresh`, unseen data, 8 x 400)

| bot | PnL | fills | notional | vs v2 (se) |
|---|---:|---:|---:|---:|
| **v2 (gamma 2.0)** | **90.7k** | 5,044 | 16.0M | |
| v1 (gamma 1.5) | 76.9k | 4,425 | 14.4M | −13.8k (3.2k), v2 ahead 7/8 |

## Agents at work (2026-11-23, from v2)

Three agents, each in its own folder with its own seeds and one core, tuning on the training generator only
(`--gen r8train`, 6 x 300, session order with balanced seats); the coordinator confirms winners on unseen data
(`--gen r8` fresh seeds, the held-out half) before anything enters the baseline.

| agent | folder | direction |
| --- | --- | --- |
| impact | `round8/agents/impact/` | rival-impact-aware fair value: track pushes that linger (R8 half-lives 1.5x R7) and remove them from the fit |
| book | `round8/agents/book/` | book sizing: crowding-adaptive size, own impact persisting across intervals, close |
| signal | `round8/agents/signal/` | the eligibility cliff: faster no-information detection, customer learning, reversed / half-informed customers |

Coordinator meanwhile: v2 vs v1 with our seat always last on fresh seeds (`c5_last_fresh`).

### Building on it

- Every switch is a constructor parameter of `raj_r8_fast.py` (fast build) or `raj_r8.py` (Harsh's build, has `rebook`,
  `warm_book`, `gate_book`). Defaults of the frozen file: `FINAL` in `round8/freeze_r8.py`.
- Test a change: add it to a variants json and run it in our slot on the same sessions, e.g.
  `python -m round8.arena8 --bench @round8/results/k2_variants.json --field r6like --gen r8train --sessions 8 --intervals 400 --seed 50000 --quiet --opts '{"order_mode": "session", "seat_map": {...}}' --out round8/results/x.json`
  then `python -m round8.pair8 round8/results/x.json --base x:VARIANT`. Use `order_mode` "session" (live-like) and
  "fixed" + `seat_of` ours / `seat` 0 (always last) as well as random: random order alone rewards over-trading.
- Keep the data protocol: tune on `--gen r8train`, confirm on `--gen r8` fresh seeds and `--gen holdout`.

## Files

| File | What |
| --- | --- |
| `round8/port_r8.py` | ports the team's R7 bots and the arena's rival engines to R8 (`round8/ports/`): R8 rules, train-half (intervals 1-150) vol and roster on the 6-interval move, horizon 6 |
| `round8/raj/raj_r8.py` | development bot = harsh_r7_v2 port + `roster_band` + `gate_floor`; its switches span every team R7 final |
| `round8/raj/raj_r8_fast.py` | the same decisions on Kalp's fast build (claude_r7_v2 port) + `gate_mode` / `gate_floor` / `floor_info` / `roster_band` |
| `round8/arena8.py` | 23-team R8 arena (PS points), `--bench` paired variants in the `ours` slot, race orders `random` / `session` / `fixed`, `seat_map`, resumable |
| `round8/pair8.py`, `round8/show8.py`, `round8/gate_probe.py` | paired tables across bench files, full arena tables, gate trace of one session |
| `round8/results/` | every bench (`*.json` per session, `*.txt` summary) |

## Data protocol (no held-out data used to build or tune)

- Embedded constants: training half of the R8 history only (`round8/port_r8.py`).
- Tuning: `--gen r8train` (generator and roster fitted on intervals 1-150), seeds 50000-50007.
- Confirmation: fresh seeds of the full-history generator (`--gen r8`), the real held-out half (`--gen holdout`).

## Results so far (r6like field: our slot + Harsh v2, claude_v2, Sayeed ports + 19 R6-modelled rivals; 8 x 400)

### Bench 1: the R7 finals ported to R8, random race order (`b1_ports`)

| bot | PnL | vs R7 final (se) | fills | notional | impact |
|---|---:|---:|---:|---:|---:|
| R7 final (kalp_harsh) | 160k | | 4,671 | 19.1M | 547k |
| harsh_v2 (ratio gate) | 195k | +35k (9k) | 5,948 | 24.4M | 165k |
| claude_v2 | 200k | +39k (13k) | 5,434 | 22.0M | 442k |
| sayeed | 178k | +17k (7k) | 3,731 | 16.4M | 545k |
| bhavay_v2 (gate off) | 223k | +63k (6k) | 6,364 | 25.8M | 389k |

### Bench 2: settings on harsh_v2, random order (`b2_h2knobs.txt`; 4 of 8 variants, the rest lost to a container restart)

quote skew 20 + end 3 / book stop 1: 208.3k (+13k, 1st on PnL) | t-gate 200.6k | retry off 196.0k | gap_w 1.25 195.7k
(harsh_v2 195.3k). C1 = harsh_v2 + quote skew 20 + end 3 / stop 1.

### Bench 5: the gate, live-like race order (fixed within a session, reshuffled per session; `b5_session`)

| variant | PnL | vs C1 (se) | ahead | fills | impact |
|---|---:|---:|---:|---:|---:|
| C1 (ratio gate) | 127.5k | | | 3,982 | 133k |
| gate off | 95.6k | −31.8k (8.4k) | 1/8 | 2,894 | 503k |
| t-gate | 105.2k | −22.3k (5.9k) | 1/8 | 3,630 | 334k |
| gate floor 0.5 | 138.3k | +10.8k (4.4k) | 6/8 | 4,288 | 206k |
| R7 final | 112.4k | −15.1k (12.5k) | 1/8 | 3,493 | 397k |

Random order rewards the gate off (bench 1); a fixed order per session (how the live broadcast race works: every bot has
its own runner process and the exchange sends to dealers in connection order, random per session) punishes it.

### Bench 6: our seat always LAST to the exchange (`b6_last`)

| variant | PnL | vs C1 (se) | ahead | fills | impact |
|---|---:|---:|---:|---:|---:|
| C1 (ratio gate) | 89.8k | | | 4,372 | 75k |
| gate off | 57.5k | −32.4k (11.7k) | 1/8 | 2,675 | 480k |
| t-gate | 68.8k | −21.0k (5.7k) | 1/8 | 4,344 | 191k |
| gate floor 0.5 | 102.2k | +12.4k (4.9k) | 6/8 | 4,319 | 189k |
| R7 final | 88.5k | −1.3k (10.6k) | 5/8 | 4,480 | 240k |

The floor (the gate never below 0.5) gains in both race tests: the ratio gate alone shrinks the signal too far.
Risk of a floor: with uninformed customers it keeps half the signal on. `floor_info` (raj_r8_fast) scales the floor by
how much the signal predicts the legs from the fair one interval before the RFQs arrived (no dealer can have traded on
them yet): ~1 with informed customers (crowded or not), falls toward 0 without information (`round8/gate_probe.py`:
informed 200 int: b_info 1.0, gate 0.72, +102k; acc_mult 0: b_info 0.28, gate 0.14, +1k).
