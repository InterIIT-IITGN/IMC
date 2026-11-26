# CLAUDE.md: IMC dealer-bot competition (team 3089)

Working notes and plan for Claude and the team. Read this first in every session.

## THE OBJECTIVE IS POINTS, NOT PnL (problem statement, "Scoring mechanism"; found 2026-10-23)

Round points P = 100 (Rounds 1-2), 1,000 (3-5), 2,500 (6-9). Three rankings, each scored ((N - r) / N)^2 x weight, N = number of teams (23), dense ranking, **r = 0 for 1st (1st gets full weight)**:

| Ranking | Weight | Who is ranked |
| --- | ---: | --- |
| Net PnL | P | teams with a **positive average PnL** over the round's sessions, by that average |
| Customer volume | P/2 | the same teams that also had >= 1 customer trade, by executed customer **notional** (quantity x price) summed over the sessions |
| Customer orders | P/2 | the same teams, by the number of RFQs **filled**, summed over the sessions |

- Max 200 per round at P = 100. **Half the points come from winning customer flow.**
- **Cliff:** zero or negative average PnL = no points from any ranking. Eligibility matters more than anything.
- Exchange trading (hedges, arb) earns no volume or orders points; the arb still counts in PnL.
- Mid-session crash counts at its actual PnL; a session where the bot did not connect counts as 0.
- Round 1 in points (`python round1/analysis/r1_points.py`): leader 156.4 (4389); **we were 53.4** (r = 0 for 1st; the earlier 141.5/44.8 used r = 1 for 1st); the five loss-leaders
  made 6/session but scored 75-100; arb-only would have scored 83; arb plus a few hundred positive-edge fills about 146.
- Tools: `round2/sim/points.py` plays a candidate as team 23 against 22 rival bots (populations r1like / competitive /
  hogwar / sleepy) in shared sessions and prints expected points, components, ranks and eligibility rate.
- Convexity (N = 23): 1st = 1.00 of the weight, 2nd = 0.92, 3rd = 0.83, 5th = 0.68, 10th = 0.37. Each step at the top is worth ~8%.
- **The organisers' published tables (R1, R2, R3) use the linear rule of PARTICIPANTS.md instead** (every team gets PnL points, B/C ranked
  among all positive-PnL teams incl. those with no customer trade). Our quadratic PS-rule recomputation: `python eval/points/official_points.py`
  -> `eval/points/scoring_r{1,2,3}.csv`, `eval/points/cumulative_scores.csv` (`--linear` reproduces theirs to 0.01).
  Cumulative after R3 (PS rule): 1. 2152 1836.8, 2. 9786 1598.2, 3. 7669 1486.0, **4. us (3089) 1330.5**, 5. 6522 1316.7 (organisers' linear: us 4th, 1724.5).
- Consequences for strategy: (1) keep average PnL clearly positive (the arb is a +28/session, sd 9 cushion);
  (2) buy volume/orders with the cheapest edge, volume cares about notional (E, C, D), orders about count;
  (3) the "tightest" bot that loses money scores zero; (4) variance matters through the eligibility cliff.

## Repository layout

| Path | What |
| --- | --- |
| `rfq/`, `demo/`, `examples/`, `PARTICIPANTS.md` | organisers' kit (do not edit `rfq/`; our R2 rules live in `round2/sim/`) |
| `round1/` | everything from Round 1: post-mortem, organisers' results, our final bots, the submission |
| `round3/` | Round 3: notes, starter, strategies |
| `round4/` | Round 4: decision, R3 recap and lessons, kit facts, task list (`README.md`); kit in `r4/` |
| `round2/` | Round 2: data, organisers' R2 kit files, the R2 simulator, strategies, ideas, experiment log |
| `tools/` | R1-era batch tools (websocket `backtest.py`, `arena.py`, `fast_test.py`) |
| `web/` | dashboard (`python web/server.py`) |

## Round 2 facts (confirmed by organisers, 2026-10-22)

- 50 RFQs per interval, 20 intervals per session, 100 sessions. RFQ size 2/4/10, equal probability.
- Products A..E. A, B settle at last price; C = 2A, D = 2B, E = C + D (= 2A + 2B).
- Two limit tiers (from the R2 kit `r2_exchange.py`; **re-check against the live R2 exchange's
  `market["products"]`** when it is available):
  - end of session (checked once, at settlement): A 50, B 50, C 25, D 25, E 20
  - during session (checked at every interval boundary, before matching): 2x those. Exchange trades that
    would take a position further beyond them are rejected. Customer fills may go past either limit.
  - penalty per unit beyond a limit, at each checkpoint: A 1.0, B 0.5, C 2.0, D 1.0, E 3.0
  - exchange fee per unit: A 0.01, B 0.01, C 0.02, D 0.02, E 0.03
- The local `rfq/` engine (updated 2026-10-25 from the organisers' new kit) now implements both limit tiers; `round2/sim/`
  `R2Engine` still subclasses it (results unchanged on the new engine). The new kit lives in `r1/`, `r2/`, `kit/`;
  run the organisers' R2 check with `python r2/r2_demo.py --bot FILE`. The old `demo/` folder is kept for the R1 tools.
- **Scoring: the PDF rule only** (squared, PnL points only for positive average PnL). The new `PARTICIPANTS.md` has a
  different, linear scoring table; the team decided to ignore it (2026-10-25).

## Round 3 facts (kit 2026-10-27; organisers' session info; details and findings in `round3/README.md`)

- **10 intervals per session, 500 sessions, 50 RFQs per interval.** The same customer ids are used for testing and each id has
  the same type (informed / random / uninformed) in every session.
- Products A, B, C; A and B settle at last price, **C = A + B**. Fixed roster of 12 customer ids (`r3/r3_rfqs.csv`, history has 20
  RFQs per interval). Limits A 50 / B 50 / C 25 at settlement, 2x during; penalties 1.0 / 0.5 / 1.5; fees 0.01 / 0.01 / 0.02.
- History analysis: FK5S, H3VN, MR8Y look informed (long-horizon signal, stable in both halves, modest); A and B have persistent
  drift (variance ratio about 3 over a session), so inventory is risky and informed flow matters a lot.
- **Simulator: `round3/sim/`** (`run.py` for PnL, `points.py` for 40-team points, `test_sim.py`). `round2/sim/` is A-E only.
  Organisers' check: `python r3/r3_demo.py --bot FILE`.
- Round 3 is worth P = 1,000. R4/R5 will add products A-G (kit folders `r4/`, `r5/` not released yet).
- **R3 result: the drift is the PnL.** A trend book on A/B (EWMA, ±100, plus C as extra exposure when the A and B trends agree,
  up to 150 per factor) earns several hundred per session on the real history (t ≈ +6), about 40x quoting. **Submission
  (decided 2026-10-29): `round3/final_submission/3089_round3.py` = Harsh's `round3/strategies/harsh_r3_v1.py`** (trend + C book +
  informed-flow tilt + every fill hedged + budgeted order/notional pricing with a clearing-price learner). Earlier candidates
  (Kalp v2, Sayeed's bot, the merged and "ace" bots in `round3/final_submission/candidates/`) tied or trailed it in Harsh's
  stricter evaluator. Risk: no trend live → negative average PnL → zero points. Details: `round3/README.md`,
  `round3/explanations/harsh_r3_v1.md`, `round3/experiments_log.md`, `round3/RUN_TABLES.md`.

## Round 4 decision (2026-11-01): same strategy as R3, volume + orders first, PnL safely positive

Go in with the R3 strategy (`round3/final_submission/3089_round3.py`, kalp_r3_v2) ported to the 200-product world: win customer volume and orders
with quote-through-fair and the adaptive controller, hedge fills, keep average PnL clearly > 0 (the gate for all points). R3 actual: **4th, 1,193.8**
(PnL ~11th 319, volume 2nd 457, orders 3rd 417; the sim had promised PnL rank 1). Recap, lessons, kit facts and task list: **`round4/README.md`**.
**Before choosing the market-making strategy, analyse the behaviour of the first 30 assets (P001-P030)**: the settlement legs of everything else (details in `round4/README.md` plan).

## Round 4 facts (kit 2026-10-31, `r4/`; no results yet, deadline 2 Nov, P = 1,000)

- **200 products P001..P200**, 12 customer ids in `r4/r4_rfqs.csv` (300 intervals, 50 RFQs each, sizes 2/4/10); `r4_data.csv` 3,001 rows (0.5 s ticks).
- P001-P030 settle at LAST_PRICE; P031-P200 settle as linear formulas of other products, many with a constant and/or `rand(lo, hi)` drawn once per
  session and unseen until settlement (see `r4/r4_settlement_rules.csv`).
- Limits and fees per product are in `PRODUCT_SPECS` of `r4/r4_exchange.py` (base products 50/100 long-short end/during, fee 0.01; formula products
  smaller limits down to 5/10, fee up to 0.05, penalties up to ~20/unit). Same two-tier check as R2.
- Customer types are **given** in `r4/r4_participant.py` `CUSTOMER_TYPES`: smart AU3P, WX2F, ZE1K (price moves their way), dumb CJ4N, DQ2W, RT3B
  (moves against them), normal the other six. Organisers' check: `python r4/r4_demo.py --bot FILE --check-only`.
- `r2/sessions/total_pnl.csv` and `timeouts.csv` were added (organisers' R2 results). The zip's `r3/sessions/` is a byte copy of R2's sessions (A-E, 100
  sessions), not R3 data, so it was not imported; the only R3 results are the aggregates in `r3/organiser_scoring_linear.csv`.

## Round 5 (kit 2026-11-06, `r5/`, deadline 6 Nov 23:59 IST, P = 1,000; branch `r5_kalp`)

- 300 products (50 base P001-P050 + 250 formula, depth up to 12), 100 RFQs per interval, 12 new customer ids (types not given; EDA: smart
  TC8R/BL2Y/PG1H, dumb YK3S/VN9G/MW1V). Kit analysis: `round5/EDA.md`. Plan and status: `round5/PLAN.md`. Log: `round5/experiments_log.md`.
- R4 lesson (organisers' live logs, `round5/analysis/r4_live/`): we lost on the exchange arb (~153k vs ~210-223k for the top cluster), not on
  flow. The R4 official points already use the quadratic rule. The top cluster's extra edge is still unexplained.
- **Fast simulator `round5/sim/`**: numpy engine with the organisers' call order, verified identical to `rfq/engine.py`; R4-calibrated rival
  field; PS-rule points; `run.py` / `grid.py` (~4.5 sessions/s on 12 cores).
- Live spec (organisers, via Harsh): **100 intervals, 150 RFQs per interval, 1,000 sessions**; customers as in the demo data.
- **Final submission (2026-11-06, ~22:00 IST): `round5/final_submission/3089_round5.py` = Harsh's `strategy_r5_v2`** (alpha book on the
  customer-impact drift + formula gap, alpha-priced customer flow with aligned fills held until just before the next check). Chosen over
  harsh_r5_v2 (A), hem_v3 (B + self-calibration gate) and Kalp's v1-v5 in a 10-bot test (`round5/arena/results9/`): alone it ties A (1,750 vs 1,757),
  in a shared arena it leads by 60-230 points. Real-time 30-interval demo clean; pre-flight passed. Previous file kept in `final_submission/candidates/`.

## Round 6 (kit 2026-11-07, `r6/`, P = 2,500; branch `kalp_r6`; start at `round6/README.md`, `round6/PLAN.md`)

- New rule set for Rounds 6-9:
  - 50 independent + 250 formula products; 400 intervals; RFQs uniform 0-300 per interval.
  - Walk-the-book impact (cap, random half-life). RFQs do not move prices.
  - Customers have a hidden accuracy on the 5-interval fair move. Their limits are bps of fair.
  - Three-tier limits for products and 50 groups; max_risk breaches, halt after 10.
  - Announced price events. Settlement at fair 1 interval after the close.
- **The zip lacks `kit/round_kit.py`, the new `rfq/` sdk and `PARTICIPANTS.md`**, so `r6_demo.py` cannot run. We have our own
  sim `round6/sim/` (tests pass) and the sdk helpers in `round6/sim/sdk6.py`.
- EDA:
  - Prices are pure Gaussian random walks; the formula gap (~1.8 bps) is below the fee.
  - Customers: smart UU9Y / FR3J / CJ2K (x ≈ 0.54-0.56), dumb CE3M / TJ3G / TN8B (≈ 0.43-0.45), the rest ≈ 0.5.
    Horizon exactly 5 intervals, pure sign model.
  - The aggregated RFQ signal predicts every product (corr 0.12 per interval, slope 0.98).
- Strategy family `round6/strategies/kalp_r6_*.py`, built from `_body_core.py` by `build.py`:
  - alpha-priced quotes plus a Kaplan-Meier margin learner;
  - a limit-priced exchange alpha book on all products at row 0;
  - total-impact tracking for the fair price; a max-risk/group trade guard.
- Sim PnL per 400-interval session: alpha 348k / balanced 329k / volume 299k / flow-only 61k / starter 7k. Replay: 251k / 242k
  / 222k / 56k / 5k.
- Crowding: exchange alpha goes to whoever trades first. Flow-only goes negative against alpha-aware rivals.
  **FINAL (2026-11-13 evening): `round6/final_submission/3089_round6.py` = `kalp_r6_final.py`** (balanced_hf + the early book in
  `on_market`, ack reconciliation, worst-case limit sizing, setup in `Dealer()`, flow-share controller at 15 %, **signal gate**,
  lean flow-loss budget, book controller, live tick seconds; E37-E43). Only cliff found: customers with no information, now
  ≈ 0 instead of −35k/session. Clone crowds: 6 bots fine, 10 bots everyone ≈ 0 (the fade is the loser there, kept for its
  edge against naive racers). Full kit imported (Drive 2026-11-13 identical). Live facts and the event test (customers do not
  foresee events) are in `round6/LIVE_FACTS.md`. R5 lesson: 1 customer order in 1,000 sessions (rank 18); R5 official points
  in `round5/results_official/`.
  Earlier recommendation (2026-11-08): `kalp_r6_balanced_hf.py` = balanced + hybrid fair (formula-implied legs) + fade of
  rivals' impact. It ties solo and wins +4k to +110k in crowded arenas. If smart customers know events: `kalp_r6_balanced_hf_ev.py`.
  Rule questions, edges and the version per answer: `round6/EDGES.md`.
- **R6 official results (Drive 2026-11-17, `r6/scoring.csv`, `cumulative_scores.csv`, `total_pnl.csv`, `timeouts.csv`)**: run on
  **100 sessions**; we were **3rd, 3,381.4** (mean PnL 106k, PnL 3rd; among the 12 eligible teams volume 9th (496M vs 1.77B), orders 6th (176k vs 625k)); 1st 7882 4,473.1. Cumulative after R6: us 7th,
  5,432.4 (1st 7669 7,313.5). 11 of 23 teams had negative mean PnL (zero points). `r6/sessions.zip` (per-session logs, 21.5 GB) still to import.
  **Analysis and R7 plan: `round7/R6_RESULTS.md`**: 7882/2792 = our exchange volume and PnL with 3.4-3.6x our flow (the whole points gap);
  8511 = pure exchange trader at 2.2x our notional, no flow; penalties are not a PnL source. Live flow was far tighter than our sim fields
  (3 % share against a 15 % target). Flow x2.1 costs ~20 % PnL in a live-like sim field (+399 points on the R6 table). Experimental bot:
  `round7/strategies/kalp_r7_x.py` (built by `make_x.py`); the incremental book was rejected (E44).

## Round 7 (kit 2026-11-15, `r7/`, P = 2,500; diff vs R6 in `round7/EDA.md`)

- Same Round 6-9 rules and code; products `K001`-`K300`, RFQ cap 280, 12 new customer ids.
- **Live testing is on 100 sessions, not the 1,000 in the kit** (organisers' update via the user, 2026-11-17). The bot does not
  read `NUM_SESSIONS`; it only raises the variance of the average PnL that gates eligibility (se ~3x the 1,000-session one).
- **Customer horizon is 4 intervals (R6: 5).** Smart VE4H / XC0Y / YW1W (0.54-0.56), dumb GW3U / VS9Y / GN9K (0.435-0.457), rest ≈ 0.5.
- Formula tree deeper (depth 8, up to 24 legs), more products at limit 5, max-risk penalty up to 346/unit.
- **FINAL (2026-11-19, late evening; user's decision): `round7/final_submission/3089_round7.py` = `round7/strategies/kalp_harsh_r7.py`**
  = Harsh's fast build with `skew_bps` 20 (+2.34k / session, t +3.3), `end_intervals` 3 and `book_stop` 1 (+0.31k, t +3.8); E61-E62,
  407 paired sessions. Pre-flight passed. Previous final (Harsh fast) in `final_submission/candidates/3089_round7_prev_harsh_fast.py`.
- **Speed build (2026-11-19, E64): `round7/strategies/kalp_harsh_r7_fast.py`** = kalp_harsh_r7 with identical outputs
  (replays, live-shaped and perturbed differential tests, solo sim and a 400-interval crowd arena all exact).
  on_market 0.89 -> 0.59 ms compute (round trip ~2.97 -> ~2.65 ms), quote 0.75 -> 0.52 ms. Not the submission
  yet. Tools: `round7/perf/ab.py`, `liveshape.py`, `difftest.py`. Opt-in `limit_sig=6` (not exact) saves ~80 us more.
- Earlier final (2026-11-19, evening): `round7/final_submission/3089_round7.py` = Harsh's bot, fast build
  (`round7/harsh/harsh_r7_v1_fast.py`: identical outputs to `harsh_r7_v1.py`, on_market ~0.9 ms, quote 2x faster; E57). Ties
  kalp_sayeed_r7 on PnL in crowded fields and wins 15-49 % more flow (23-team arenas 1st on points; E60 crowd: +2.0k PnL, +49 %
  fills); with only one rival it trails by 4.5-12.6k (its flow controller chases that rival). All results:
  `round7/results/R7_CANDIDATE_TABLES.md`; final head-to-head `round7/analysis/final_h2h.py` (E60). Previous final below kept as
  `final_submission/candidates/3089_round7_prev_kalp_sayeed.py`.
- Previous final (2026-11-19, afternoon): `round7/strategies/kalp_sayeed_r7.py` (defaults) = Sayeed's
  bot (`round7/sayeed/sayeed_r7.py`: book adds fresh lots every interval, gain measured from the screen) + Kalp's live engineering
  (BLAS pin, GC, limit repair, breach-tightened caps, sdk fallback). Beat Kalp's final everywhere (E50-E55): alone in the crowd
  126.7k vs 75.6k, shared 300-session arena 107.4k vs 31.0k, holdout +17.9k vs −2.2k, real-time runner +37.9k vs −10.4k (3 rotated
  seats) and +58.5k vs +1.3k on held-out rows; first to the exchange in 75-93 % of intervals. Kalp's fade / book controller and
  paying penalties for flow were tested and rejected (E52-E53). Both lose with uninformed customers (−8.8k vs −14.4k).
  Tests: `round7/analysis/h2h_teammates.py` (shared arena + points), `round7/analysis/sayeed_vs_kalp.py` (attribution, ablations).
  Speed work E56 (identical outputs, on_market ~0.9 ms, quote 2x faster); in the real-time runner the seat order (~240 ms) dominates.
- Previous final (2026-11-17, now `final_submission/candidates/3089_round7_prev_kalp_F1.py`): `kalp_r7_final.py` with the flow budget F1 (loss_frac 0.35,
  boost_max 20; E46-E47): x2 fills / x2.3 notional for ~16 % PnL in the live-calibrated field (`war` x4, mixed6, 400 int), +399 points on
  the R6 table; holds when half the rivals buy flow too, fails only against six clones of itself. Previous (loss_frac 0.08) in
  `final_submission/candidates/`. Multi-window kit EDA: `round7/EDA.md`.
- **Speed work (2026-11-17, E48, same outputs):** the bot pins numpy's BLAS to one thread before `import numpy`. Threaded
  OpenBLAS made every callback 3-4x slower as a round trip (hedge 13.3 vs 3.1 ms), and E33's "live is single-threaded" was
  never shown. Also: GC freeze, vectorised quote rounding, race-path bookkeeping deferred to the next callback. Verified with
  `round7/perf/` (record / replay / runner_bench): 52k replayed callbacks identical. With BLAS pinned, ~2 ms per round trip is
  the runner pickling the market, more than our compute. The kit forbids `ctypes` (pre-flight). The R7 body now differs from R6's,
  so `build.py --sync` needs `--force`.
- Submission candidate (2026-11-15, superseded): `round7/strategies/kalp_r7_final.py`: the R6
  final body with R7 constants, roster and horizon 4 (`build.py --sync` derives the body from round6). Every R6 setting re-tested
  on R7 holds (`round7/experiments_log.md` E1-E8). Solo 400 int: 274k per session (sd 61k); replay 289 int: 161k (horizon 5 would give 144k);
  mixed crowd: 12k vs 2k for the crowd; uninformed customers ≈ 0. Sim: `round6/sim/` with `--round r7`.
- Scoring: quadratic PS rule; ignore the linear table in `PARTICIPANTS.md` (re-confirmed by the user 2026-11-15).
- **Harsh's R7 work (2026-11-19, branch `harsh_r7` = kalp_r7 + raj_r7 + sayeed_r7 + this): start at `round7/harsh/README.md`.**
  - **Arena.** A 23-team shared arena (`round7/harsh/arena23.py`, PS points, rivals modelled on the R6 live table).
    - It replaces each bot's clock with the session clock: Kalp's bot reads `time.monotonic()`.
    - The sim engine now sends `winner` in customer results, as the live runner does.
  - **Kalp's engine fails in a crowd.** Every bot on it pays ~237k impact a session and is near or below the eligibility
    cliff. Sayeed's screen-priced book led every field.
  - **`round7/harsh/harsh_r7_v1.py`** = Sayeed's architecture plus three changes:
    - a book inventory skew (+6k / +18k a session);
    - a rival-aware flow budget (live results name the winner);
    - an interval-limit safety in `hedge()`.
    - All constants come from the training half only (intervals 1-150).
  - **Final test, fresh seeds:** 57.9k a session, 1st on volume and orders, 2nd on PnL; P(1st on points) 0.97. On the real
    held-out half, every book bot loses in the 23-crowd; harsh the least (-1.4k).
- **Harsh's `round7/harsh/harsh_r7_v2.py` (2026-11-20) = Bhavay_r7_v2 + a ratio signal gate (`gate_mode="ratio"`); README section v2.**
  - Kalp's seat claim checked with a fixed-exchange-order seat test (`round7/harsh/seats.py`, 4 team bots, seats rotated,
    8 x 400): Bhavay_r7_v2 collapses behind other bots (seats 3-4 −24k / −34k, 16.5k below kalp_harsh_r7_fast, se 3.0k);
    Akshit's ties Kalp's; Sayeed's is as stable and +5.0k (1.1k). Ablation: the cause is the signal gate switched off.
  - The gate measures the share b of the predicted move still earned from the price we saw (~0.8 in seat 1, 0.1-0.3 behind
    three same-signal bots). The ratio gate = posterior mean of b (prior 1), so it starts open and follows crowding.
  - v2 vs Bhavay_r7_v2: seat test +25.3k (se 2.2k, 8/8, better in every seat, half the impact); 23-team random-order arena
    (training generator, 12 x 400) −3.3k (3.2k), still 1st x3. Not run (stopped by the user): held-out half, fresh-seed
    arena, real-time runner (`round7/harsh/confirm_v2.sh`).

## Round 8 (kit 2026-11-20, `r8/`, P = 2,500; branch `raj_r8`; start at `round8/RESEARCH.md`, `round8/raj/README.md`)

- Same Round 6-9 rules and code; products `M001`-`M300`, RFQ cap 320 (mean 168 / interval, +23 %), 12 new customer ids.
- **Customer horizon is 6 intervals** (peak at exactly 60 rows in both halves). Smart EL5P / WL2X / HL4I (0.556-0.568), dumb
  FI8G / MH8G / WC5L (0.441-0.454), rest ~0.5. Customers do not foresee events (`round8/analysis/event_foresight.py`).
- Fee 2.5 bps (R7 2.0); impact half-lives ~1.5x longer (indep median 16.8 s); penalties higher (max-risk up to 615 / unit).
- Tools: `round8/port_r8.py` (R7 bots and rival engines -> R8, train-half constants), `round8/arena8.py` (23-team arena,
  paired `--bench`, race orders random / session / fixed, resumable), `round8/pair8.py`, `round8/show8.py`.
- **BASELINE (2026-11-23, v2 = book gamma 2.0): `round8/final_submission/3089_round8.py`** = Kalp's fast build of the R7 final + Akshit's book
  settings + Harsh's ratio gate + a gate floor 0.5 scaled by the signal's information (new). Beats every R7 final port when
  the race order is fixed per session (live-like: 138k vs R7 final 112k, gate off 96k) and when always last (102k vs 89k
  / 57k). Random-every-row order alone rewards the gate off (bhavay_v2 223k) and is misleading. Pre-flight passed.
  Details, evidence, how to build on it: `round8/raj/README.md`.
- **FINAL (2026-11-24): `round8/final_submission/3089_round8.py` = v3 = v2 + rival-impact tracker + bridge.** Live, every
  dealer's on_market() sees the interval-boundary prices (rfq/runner.py accept_market); our sim showed later seats the
  earlier seats' trades. With that fixed (`round8/agents/impact/bench_x.py` "live_open"), on unseen data: fresh seeds
  356.4k vs v2 139.8k, held-out half 104.4k vs 47.1k, always last 202.5k vs 23.7k, uninformed +9.3k vs -26.2k.
  Reviewed, live-path tested, pre-flight passed. Details: `round8/raj/README.md` FINAL STATUS.
- **Live R8 impact half-life is HALF the kit's (organisers, via Harsh, 2026-11-24).** Bots read `impact_half_life` from the
  market; test with `python -m round8.harsh.bench_h ... --opts '{..., "hl_mult": 0.5}'` (arena8 + live open + hl_mult).
- **Live exchange disconnects a dealer above 500 messages / second** (`rfq/exchange.py:247`).
- **harsh_r8_v1 (2026-11-24, branch `harsh_r8`): `round8/strategies/harsh_r8_v1.py`** = v3 + intra-interval trades against the
  tracker's clean fair (`gap_k` 0.4, margin 3 bps: fade rival pushes beyond the move still to come, buy screens that fell
  back) + a live-only message-rate guard. Tuned on r8train only (benches A, B); on unseen data vs v3, paired, all 8/8:
  fresh seeds 417.6k vs 302.3k (+115.3k, se 11.0k), held-out half +49.8k (5.0k), three v3-clone rivals +72.7k (13.4k, v3
  loses PnL rank 1), kit half-life +82.5k (9.8k), uninformed customers +5.4k vs v3 -12.1k (v3 ineligible). R7 submission
  ported: 39.2k, worst session -164.8k. Details, risks: `round8/harsh/README.md`. Not yet the submission file.
  Real time (Kalp's backtester, kalp_r8 E12-E17) reversed this: raj_v3 beat harsh_v1 (E14, 100 sessions: +15.8k, +1,251 orders);
  the intra-interval trades need speed and fill the limits customer orders need. kalp_r8 removed the fast simulator
  (`round8/TESTING.md` there: real-time backtester only).
- **harsh_r8_v2 (2026-11-26, branch `harsh_r8`): `round8/strategies/harsh_r8_v2.py`** = raj_v3 + customer-flow budget x1.3
  (`flow_mult`: loss_frac / lf_lo / lf_hi 0.455 / 0.26 / 0.78) + v1's live-only rate guard; no intra-interval trades.
  `flow_mult=1` reproduces raj_v3 exactly. Why: live-like points (`round8/harsh/live_points.py`: our row on the R7 live table x
  real-time ratios, the other 22 teams x1-3) say flow ranks are where points are cheap (+1 % PnL ~ +2 % flow); every L2c cut
  variant (incl. E18's leader R_qa2_L2c, -273) scores below raj_v3. Budget x1.3: real time on the harsh_v1 base (E15, 20) +391
  orders at +5k; fast sim on the raj base (6 paired x 200) +502 orders (t +2.9), +1.4M, -3.8k (t -1.3), live-like +59.
  q_alpha 3 (off, test option) costs flow on the raj base (fast sim -13 % orders). Deciding real-time test E19
  (`round8/fields/bt_e19_h.json`, `round8/backtest/remote/e19_h.sh`, run on the workstation's kalp_r8 checkout; decision rule
  in the script) not run yet. Not yet the submission file (`final_submission/3089_round8.py` is still raj_v3).

## What Round 1 taught us (details: `round1/POSTMORTEM.md`)

1. R1 had 3 RFQs per interval x 12 intervals = 36 per session. Customer flow was tiny. Almost the whole
   field earned its PnL from the B - 2A exchange gap arb (gross ~13-15 per session per team).
2. Every one of the 3,600 RFQs cleared at a price *through* the exchange mid (mean -0.10 per unit for the
   dealer). Five teams took 90% of the flow and lost 5-9 per session on it. Our bot correctly refused that
   flow (12 wins, all at positive edge vs fair), so "our undercutting failed" really means "matching those
   prices would have lost money".
3. We finished 12th of 23 (8.31/session vs 10.02 for 1st). The gap to 1st was arb execution (1.5/session
   less gap captured: more exits to flat, smaller average size) plus customer-trade noise, not RFQ pricing.
4. Customers were uninformed: their side predicts nothing about later moves (|t| < 1 at every horizon).
   Scoring is total PnL over 100 sessions, so it is close to risk-neutral. Inventory from random flow has
   zero expected cost. **Hedging only buys variance reduction we are not paid for**, at a fee per unit.

## Round 2 thesis (written before the scoring rules were read; PnL-centred, see the objective section above)

- Flow is 28x larger (1,000 RFQs, ~5,300 units per session). Customer flow, not the exchange arb, decides R2.
- **Undercut everyone, but against fair value, not the exchange price.** Fair = settlement formula on the
  exchange prices of A and B (C: 2A, D: 2B, E: 2A + 2B). The C/D/E exchange gaps (sd ~0.11, half-life ~6 s)
  are pure edge for a formula-priced dealer, and an exchange-priced rival cannot see them. We can beat a rival
  quoting off the exchange price and still be above fair.
- We see every RFQ's winning price (`on_customer_result`), so we can learn the clearing price per
  product/side/size online and quote one tick better whenever that still clears our reservation price.
- **No hedging. Inventory is managed only by skewing quotes.** The flow is two-sided and random, so skew
  turns it around quickly. Skew exists for limits and penalties, not for risk.
- The one exception, behind a flag (`penalty_guard`, default on): if a position is still past a limit
  when a penalty checkpoint is near, trading that excess costs 0.01-0.03 per unit against a 0.5-3.0
  penalty. It only trades units that would otherwise be penalised. Turn it off to be strictly hedge-free.

## Plan

Status: [x] done, [~] in progress, [ ] to do.

### Phase 0: post-mortem and housekeeping
- [x] Decompose R1 results (customer vs exchange PnL, clearing edges, arb execution, informed-flow test)
- [x] `round1/POSTMORTEM.md` with the findings and the scripts that produced them (`round1/analysis/`)
- [x] Restructure: `round1/` (results, final bots, submission, analysis); remove superseded bots and junk
- [x] `round2/` skeleton: data, kit, sim, strategies, explanations, IDEAS.md, experiments_log.md

### Phase 1: an R2 simulator we can trust (`round2/sim/`)
- [x] `R2Engine`: subclass of `rfq.engine.Engine` with interval limits (checkpoint at every boundary,
      2x), end limits at settlement, exchange-trade rejection on interval limits, customer fills not
      limited
- [x] Prices: replay windows of `r2_data.csv` and a synthetic generator fitted to it (A, B random walks;
      C/D/E = formula + independent AR(1) gaps), so we can run thousands of independent sessions
- [x] Customers: 50 per interval, sizes 2/4/10, hidden limit offset (configurable; unknown live)
- [x] Opponent field: `FieldDealer` scenarios for the best rival price per RFQ (R1-calibrated "through
      mid", rational tight, rational wide, exchange-priced vs formula-priced), plus real bot files
- [x] Runner CLI with multiprocessing; reports PnL split into customer edge vs fair, inventory
      mark-to-settlement, fees, penalties; paired comparison between bots
- [x] Validate: a zero-quote bot scores 0; organiser starter bot behaves as expected; limits and penalties
      fire exactly when they should (unit tests in `round2/sim/test_sim.py`)

### Phase 1b: toxic flow (user request 2026-10-23: "some customers will be toxic and some normal")
- [x] `ToxicCustomers` in the sim: a population of toxic and normal customers. A toxic customer's side
      follows the fair-value move over `horizon` updates with probability `accuracy`. Situations in
      `run.py --toxic`: clean, light, heavy, regime (toxic only some intervals), fast (horizon 2),
      slow (horizon 40), pool (random customer per RFQ from 200 ids), anon (ids carry no information)
- [x] Sim reports toxic units filled and PnL on them per bot
- First numbers (starter bot, mixed field): for a bot that does not hedge, a toxic unit costs ~0.6-1.7
  at settlement, several times a normal edge. Detection is required for the skew-only strategy.
- [x] `ToxicityModel` in the strategy, three layers:
  1. **VPIN** (the problem statement's measure): volume-bucketed |buy - sell| / volume of customer RFQ
     flow, per factor (A-exposure and B-exposure of each RFQ). We see every RFQ's side and size, so no
     bulk classification is needed. High VPIN -> widen edges and shrink size budget.
  2. **Per-customer markout**: for every RFQ (won or not) record the customer's side and the fair-value
     move over the next interval. A shrunk (Bayesian) mean markout per `customer_id` flags toxic
     customers, which we then quote wide or decline. Works when ids are stable (R1 used the kit's
     positional ids); does nothing harmful when they are not.
  3. **Flow alpha**: when VPIN says flow is informed, shift fair value toward the direction of
     current customer imbalance (informed flow predicts the move).
- [x] Tested in every toxic situation (field medium): gated layers cost -15 ± 18 in clean flow and gain
      +51 to +988 per session when toxic (`round2/experiments_log.md`). Implemented in `kalp_r2_v3.py`

### Phase 2: strategies (`round2/strategies/`, ideas in `round2/IDEAS.md`)
- [~] `kalp_r2_v1..v4` (was `skew_mm`): formula fair + factor and per-product inventory skew + worst-case fill budget per
      product side + online clearing-price learner (undercut by a tick when profitable). No hedging.
- [x] Candidate bots: 32 in `round2/candidates/` (price_, risk_, info_, hyb_), pre-flight clean, ranked in the arena
      (`round2/candidates/README.md`, experiments log). hyb_01-03 are still unmodified v4 copies (agent rate limit)
- [ ] Next from the tournament: (1) a proper arb + market-making combination (capacity-aware; hyb_04 loses to v4 alone),
      (2) fix or drop risk_04/risk_05/price_06 (quote through fair), (3) tune hyb_01-03, (4) a more adversarial field
- [x] Opponent ports: R1 sim-arena archetypes rewritten for five products, as a realistic field
- [ ] Optional exchange-gap arb overlay (off by default: user wants no exchange trading for inventory;
      the arb is a separate profit source and is a decision for the team)

### Phase 3: tooling
- [x] Web dashboard: tabs Arena / Backtest / Dataset only (all R1 tabs and code removed); Arena runs 45 bots through
      `round2/sim/arena.py` (pit and heats modes, leaderboard, risk-return, head-to-head, recorded sessions)
- [x] README and `round2/README.md` commands

### Phase 4: tune and pick
- [~] Tune on synthetic prices, confirm on `r2_data.csv` replay windows, across all field scenarios
      (v4: factor skew, dead zone, batch awareness tuned with `round2/sim/sweep.py`; still to tune:
      min_edge, ramp, hidden-limit prior, oversub)
- [ ] Robustness: field 2x tighter/wider than expected, hidden-limit ranges, rival formula pricing
- [x] Final bot `round2/final_submission/3089_round2.py` = `harsh_r2_v1` (beat v7 in every arena field; see experiments log), pre-flight passed

## Open decision for the team: hedging

Current best: `round2/strategies/kalp_r2_v4.py` (no hedging, penalty guard on). Measured (experiments log,
2026-10-23): edge is steady (sd ~16/session); all losses are factor inventory (X_A = A+2C+2E, X_B = B+2D+2E).
Because 50 RFQs match at once, skew-only has a session sd floor of ~250-300 and loses in ~20-40% of
sessions. `factor_hedge_band=0` (trade A/B to keep factors flat) cuts sd to ~110 and losing sessions to
~9-13% for ~14/session in fees, with the same edge. It is OFF until the team decides. Over 100 sessions
the no-hedge total is still very likely positive (se of the mean ~+-30); the hedge buys certainty, not mean.

## Working rules

- Measure with paired comparisons on identical sessions (same seeds). One session is noisy.
- Never tune and report on the same price windows; synthetic for tuning, replay for confirmation.
- Bots: standard library + numpy + `rfq.sdk` only, no file I/O, every method < 1 s and wrapped in
  `try/except`, constructor parameters all defaulted.
- Log every tried idea (good or bad) in `round2/experiments_log.md` with the numbers.
- Use the scratchpad for throwaway output; `out/` is git-ignored if you need a local folder.
