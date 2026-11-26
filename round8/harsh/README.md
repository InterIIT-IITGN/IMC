# harsh_r8_v2 (2026-11-26): the current recommendation

**Bot: `round8/strategies/harsh_r8_v2.py`** = Raj's v3 (`raj_r8_v3` = `round8/final_submission/3089_round8.py`) with ONE decision
change: the customer-flow budget is **1.3x** (`flow_mult` 1.3: `loss_frac` / `lf_lo` / `lf_hi` 0.35 / 0.2 / 0.6 -> 0.455 / 0.26 /
0.78). Plus harsh_r8_v1's live-only message-rate guard, and test options that are off by default (`q_alpha`, `q_pos`, `l2_cut`).
With `flow_mult=1` it is raj_v3 exactly (every recorded field of a paired session identical, for us and the 22 others).

## 1. What the evidence says (real-time backtester first; Kalp's runs on kalp_r8, `round8/experiments_log.md` there)

| finding | numbers (per session, paired on the same sessions) | v2 |
| --- | --- | --- |
| raj_v3 is the best base in real time | E14 (100): 261.4k, 8,542 orders, 31.8M, 1st on points 91 %; vs harsh_v1 +15.8k (t +5.0), +1,251 orders (t +10.3); E17 (57) +22.7k, +1,357 orders | base = raj_v3 |
| v1's intra-interval trades need speed and eat limit room | quiet machine E12: tie; loaded E12b / E14 / E17: −16k to −56k; base-product position at customer fills 0.80 of the limit vs 0.37, so fewer orders | none (`gap_k` 0) |
| the L2c cut buys PnL with orders | E17 cut 10: +21.4k (t +4.3), −1,679 orders, −4.2M; E18 (30-session interim): cut 10 +52k / −3,352 orders; qa2 + cut 10 +58k / −3,220; cut 20 +19k / −1,630 | off |
| the flow budget buys flow cheaply | real time, harsh_v1 base (E15, 20 sessions): x1.3 +391 orders (t +1.5), +5.0k PnL; x0.7 −419 orders (t −2.4), +5.2k (noise). Fast sim, raj_v3 base (below): x1.3 +502 orders (t +2.9), +1.4M (t +3.4), −3.8k (t −1.3) | **x1.3** |
| q_alpha 3 (weigh the expected move 3x in quotes) | real time, harsh_v1 base: E14 +11.2k, +441 orders; E17 +3.1k, +35. Fast sim, raj_v3 base: +5.3k (t +0.8), −729 orders (−13 %, t −3), −2.7M. On raj_v3 most fills are relief fills against our view, and 3x prices them out (a soft cut) | off (test option) |
| L1off, L2cBig, cut 30, order bonus, S7 room, S1 small-RFQ bonus | noise on PnL, or flow lost, or −18k to −43k | not used |

Live R7 logs (`round8/LIVE_SESSIONS_ANALYSIS.md` on kalp_r8) say the same about points: customer flow loses money for every
team, so the ranking is about its price; the flow leaders (2477, 2792: 7.2k / 6.9k orders a session) finished 4th and 6th on
points with mid-table PnL, and we were 5th with the most exchange alpha but PnL rank 8.

## 2. Points: why flow, not more PnL (`python -m round8.harsh.live_points`)

The backtester's points rank our own variants against each other (8 of 23 bots in E18 are raj_v3 clones), so a clone that gives
up flow to its siblings and tops PnL scores well there. Live we are one bot among 22 other teams. Model: our row on the **R7 live
table** (`r7/scoring.csv`) x (raj_v3 / R7-submission port in real time, E12: PnL 2.47, notional 1.87, orders 2.55) x (variant /
raj_v3); the other 22 teams x g in {1, ..., 3}, separately for PnL and for flow (25 fields, PS rule). Grid mean:

| variant (ratios to its own base) | source | xPnL | xNotional | xOrders | live-like points | vs raj_v3 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| raj_v3 | | 1 | 1 | 1 | 3,691 | |
| **flow budget x1.3 (= harsh_v2)** | fast sim, raj base | 0.976 | 1.077 | 1.085 | **3,750** | **+59** |
| agreeing-side boost (q_pos 3) | fast sim, raj base | 0.989 | 1.059 | 1.024 | 3,708 | +17 |
| q_alpha 3 + budget x1.3 | fast sim, raj base | 1.083 | 0.893 | 0.921 | 3,592 | −99 |
| q_alpha 3 | fast sim, raj base | 1.033 | 0.848 | 0.873 | 3,533 | −158 |
| q_alpha 3 | real time E14 / E17, harsh base | 1.046 / 1.017 | 1.022 / 0.943 | 1.061 / 1.008 | 3,728 / 3,635 | +37 / −56 |
| R_L2c20 | real time E18 (30) | 1.094 | 0.948 | 0.735 | 3,609 | −82 |
| R_L2c | real time E17 / E18 | 1.106 / 1.255 | 0.797 / 0.630 | 0.710 / 0.455 | 3,526 / 3,337 | −165 / −354 |
| R_qa2_L2c (E18's leader in its own arena) | real time E18 (30) | 1.282 | 0.651 | 0.477 | 3,419 | −273 |
| harsh_v1 | real time E14 | 0.940 | 0.898 | 0.854 | 3,498 | −193 |

Live PnL ranks are tight at the top (R7: 95.6k, 73.2k, 72.7k, 71.1k) and flow ranks wide, so around raj_v3 +1 % PnL is worth
about +2 % flow (`--grid`). Refusing flow for PnL is a loss; buying flow at ~1 % PnL per 3 % flow is a gain. The controller
still follows the field: `lf` rises while a rival out-fills us (every customer result names its winner) and falls with a
comfortable lead, so the larger budget is spent only where the field asks for it. PnL stays far from the eligibility cliff
(raj_v3: every real-time session positive, worst 85-136k; the budget costs ~2-3 %).

## 3. Checks run on this machine (light: identity, pre-flight, unit tests, two small fast-sim runs)

| check | result |
| --- | --- |
| `flow_mult=1` vs raj_v3, one paired 40-interval session | identical (all fields but CPU time, us and the 22 others); 0 internal errors with every option |
| pre-flight `r8/r8_demo.py --check-only` (`results/preflight_v2.txt`) | passed; 255 money-losing warnings, as raj_v3 (flow-buying quotes) |
| live path (`test_live_path_v2.py`), rate guard (`test_rate_guard_v2.py`) | pass |
| fast sim, 6 paired sessions x 200 intervals, fresh seeds (`--gen r8`), live-like open, kit half-lives (`results/D_v2_sanity.*`, `D_v2b.*`) | table in section 2. Direction only: the team's rule (kalp_r8 `round8/TESTING.md`) ranks bots in real time only, and raj_v3 itself differs between the two runs (162.6k vs 156.4k), so pairing holds within a run only |

## 4. Deciding test: E19, real time, on the workstation (not run yet)

`round8/fields/bt_e19_h.json`: raj_v3, **harsh_v2**, v2_f16 (budget x1.6), v2_qpos, v2_qa3, R_qa2_L2c, R_L2c20, best_r8_qa3, harsh_v1
(a fader, as live has) + 6 crowd + 8 impact dealers. `round8/backtest/remote/e19_h.sh` (its header lists the files to bring onto the
kalp_r8 checkout) runs a 12-interval smoke test, then 50 sessions, 5 at a time (~6 h), seeds 940000.., live R7 impact cap, kit
half-lives, and writes `bt_e19_h_pairs.md` (paired vs raj_v3 + live-like points) and `bt_e19_h_full.md`. Decision rule, fixed
before the run: submit the candidate with the highest live-like points among those with PnL t > −3 vs raj_v3 and no losing
session; raj_v3 if none beats it. `round8/final_submission/3089_round8.py` is still raj_v3.

## 5. Risks

| risk | cover |
| --- | --- |
| x1.3 measured on the raj base only in the fast sim (real time: harsh base, 20 sessions) | E19 (real time, raj base, 50 paired sessions, x1.0 / x1.3 / x1.6) |
| a flow-heavy live field keeps `lf` at its ceiling (0.78) all session | flow costs ~40 bps of notional; raj_v3's real-time PnL is 200-260k with every session positive |
| customers carry less information live | the gate scales the expected move (0 if uninformed); the budget is a share of profit made, so it shrinks with PnL |
| live half-life (kit's per Kalp's R6/R7 fit, or half per the organisers' note) | read from `market["products"]`; the budget does not depend on it |
| message rate | ~1 message per callback (the runner batches 500 items), a few a second; guard at 300 / s, live only |

---

# harsh_r8_v1: Round 8 bot (branch `harsh_r8`, from `raj_r8`)

> Superseded by harsh_r8_v2 above: in Kalp's real-time backtester raj_v3 beat v1 (E14 +15.8k, +1,251 orders). The fast-simulator
> results below hold in a no-latency engine only.

**Bot: `round8/strategies/harsh_r8_v1.py`** = Raj's v3 (`round8/final_submission/3089_round8.py`, our R7 lineage + rival-impact
tracker + bridge) + **intra-interval trading against the clean fair** (`gap_k` 0.4, `gap_margin_bps` 3) + a live-only
**message-rate guard**. Tuned on the training-half generator only; confirmed on data never used for tuning (below).

## 1. Strategies the team has for R8 (what each does, how it fares)

| family | files | idea | R8 verdict |
| --- | --- | --- | --- |
| Kalp R6 lineage | `round8/ports/kalp_*`, kalp_r8 `kalp_r8_core.py` | alpha-priced quotes, alpha book on every product, flow-share controller | pays ~500k impact a session in a crowd; 40-55k in the arena (kalp_r8 E1) |
| Sayeed design (R7) | `round8/ports/sayeed_r8.py` | robust fair from all 300 screens; screen-priced book each interval (liquidity x (gain - fee) / gamma, limit-priced); budgeted flow | the architecture every strong team bot uses; without a tracker it absorbs rivals' pushes into its fair |
| Bhavay v2 = **our R7 submission** | `round8/ports/bhavay_v2_r8.py` | Harsh fast build, signal gate OFF | live R7: 52.8k (PnL 8th); collapses from late seats |
| Harsh v1 / v2 (R7) | `round8/ports/harsh_v*_r8.py` | Sayeed + book inventory skew + rival-aware flow budget + interval-limit safety; v2 ratio gate | basis of v2 / v3 |
| Raj v3 (R8) | `round8/final_submission/3089_round8.py` | v2 + **rival-impact tracker** (price updates without a clock move are impact; ours from the acks, rest rivals'; removed before the fit) + **bridge** (remaining move of each RFQ conditioned on the move already seen) | best team bot before this work |
| **harsh_r8_v1** | `round8/strategies/harsh_r8_v1.py` | v3 + intra-interval trades + rate guard | this README |

## 2. R8 facts used

| fact | source | how the bot uses it |
| --- | --- | --- |
| customer horizon exactly 6 intervals (60 rows), both halves | EDA (`round8/EDA.md`) | `horizon=6`: signal decay, customer scoring, gate, bridge |
| smart EL5P / WL2X / HL4I, dumb FI8G / MH8G / WC5L, rest ~0.5 | train half only (intervals 1-144 scored) | embedded `ROSTER` prior (600 RFQs), updated live |
| customers do not foresee events; events are coin flips | `round8/analysis/event_foresight.py` | events ignored (no directional edge; scoring is risk-neutral) |
| live impact half-life is **half** the kit's (organisers, via the team) | user | read from `market["products"]`; every test here runs with `hl_mult` 0.5 |
| live: every dealer's `on_market()` sees the boundary prices; book batches arrive afterwards as impact-only updates | `rfq/runner.py accept_market`, impact agent | tracker + live-like open in every test (`bench_x` `live_open`) |
| fee 2.5 bps, formula gap 1.8 bps < fee | kit | no arb; every exchange gain is net of `fee_rate` from the market |
| exchange closes a dealer's socket above **500 messages / second** | `rfq/exchange.py:247` | v1 rate guard (live only) |
| RFQs 0-320 per interval, 400 intervals, 100 sessions | organisers | timing checked at 320; se of the mean over 100 sessions ~1/10 of the session sd |

## 3. What is new in v1

1. **Intra-interval trades (`_gap`, `gap_k` 0.4).** Between books (rows 1-9 and after the opening race) every price update
   re-reads the gain from the screen against the tracker's clean fair: gain = expected move still to come (after this
   interval's match) + log(fair / screen). Pushes beyond the move still to come are faded; screens that fell back below it are
   bought. Size `gap_k` x liquidity x (|gain| - fee - 3 bps), limit-priced at 80 % of the net gain, inside the same worst-case
   product / group limits as the book (quotes that may fill and orders in flight counted). The code path existed in v3 (off);
   v1 turns it on and vectorises it (bit-identical results, `vars_ident.json`).
   *Why it works*: with the tracker the fair no longer contains the crowd's impact, so when the screen-priced books (ours
   included) all push the same way at the open, the overshoot is visible and fades with the half-life. Half-lives are halved
   live, so the push decays twice as fast: fading it pays sooner. If we were early in the race we sell back to the late books;
   if we were late we fade them.
2. **Message-rate guard (live only).** Above 150 messages in a sliding second no intra-interval trade is sent; above 300
   quote() leaves the quotes already live. The book, limit repair and the close always go. Inactive in the simulator (no
   `closes_at`), so every sim result is unchanged (`vars_ident2.json`: bit-identical).

## 4. Tuning (training-half generator `r8train` only; live-like open; half-life x0.5; session race order, seats spread)

Tool: `python -m round8.harsh.bench_h` (= arena8 + `bench_x` live open + `hl_mult`). Report: `python -m round8.harsh.report_h FILE`.

**Bench A** (`results/A_tune.*`, seeds 70000-70007, 8 x 300, paired vs v3):

| variant | PnL / session | diff (se) | t | ahead | fills | notional | exch. impact |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| v3 | 234.3k | | | | 8,492 | 28.3M | +170.6k cost |
| **gap_k 0.5** | **325.5k** | **+91.2k (10.1k)** | **+9.0** | **8/8** | 8,965 | 32.9M | −182.4k (a gain) |
| gap_k 1.0 | 291.1k | +56.8k (11.6k) | +4.9 | 7/8 | 8,323 | 31.2M | −169.2k |
| book_gamma 1.5 | 223.2k | −11.1k (2.9k) | −3.8 | 0/8 | 7,955 | 27.4M | |
| book_gamma 2.5 | 235.0k | +0.7k (5.5k) | +0.1 | 4/8 | 8,443 | 28.1M | |

**Bench B** (`results/B_tune.*`, NEW seeds 71000-71007, 8 x 300, paired vs gap_k 0.5):

| variant | PnL | diff (se) | t | ahead |
| --- | ---: | ---: | ---: | ---: |
| gap_k 0.5 | 334.5k | | | |
| gap_k 0.3 | 346.8k | +12.3k (6.1k) | +2.0 | 6/8 |
| gap_k 0.7 | 300.9k | −33.6k (7.0k) | −4.8 | 0/8 |
| gap margin 3 bps | 341.8k | +7.2k (2.8k) | +2.6 | 7/8 |
| book_gamma 2.5 | 326.0k | −8.5k (10.4k) | −0.8 | 5/8 |

Choice: `gap_k` 0.4 (the peak is 0.3-0.5; the smaller side is also safer against live latency and rivals who fade too),
margin 3 bps, book gamma 2.0 unchanged. No penalties, no breaches, no losing session anywhere.

## 5. Confirmation on data never used for tuning (`run_confirm.sh`, `results/C*`)

Final v1 (`v1_frozen_c.py` = `round8/strategies/harsh_r8_v1.py`, gap_k 0.4, margin 3 bps) vs v3, paired (same sessions, same
22 rivals, same seat), live-like open, session race order, our seat spread over 1-23. `gen r8` = generator fitted on the
FULL history (fresh seeds); `holdout` = the real intervals 151-300 replayed. Neither was used for tuning.

| check | v3 PnL | **v1 PnL** | v1 - v3 (se) | t | v1 ahead | v1 worst session | points v3 -> v1 (ranks PnL/vol/ord) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| C1 fresh seeds, hl x0.5, 8 x 400 | 302.3k | **417.6k** | **+115.3k (11.0k)** | +10.5 | 8/8 | 274.1k | 5,000 -> 5,000 |
| C2 real held-out half, hl x0.5, 8 x 139 | 106.0k | **155.8k** | **+49.8k (5.0k)** | +10.0 | 8/8 | 103.0k | 5,000 -> 5,000 |
| C5 three rivals run v3 (smarter field), 8 x 250 | 151.4k | **224.0k** | **+72.7k (13.4k)** | +5.4 | 8/8 | 84.3k | **4,478 (2,1,0) -> 5,000 (0,0,0)** |
| C3 kit half-life (hl x1.0), 8 x 250 | 198.0k | **280.5k** | **+82.5k (9.8k)** | +8.4 | 8/8 | 177.3k | 5,000 -> 5,000 |
| C4 customers carry no information, 8 x 250 | **-12.1k** (8/8 sessions < 0) | **+5.4k** | **+17.4k (1.9k)** | +9.3 | 8/8 | -2.9k | **0 (ineligible) -> 5,000** |

C1 also ran bench A's setting (gap_k 0.5, margin 1 bp): 402.8k, +100.5k vs v3 (12.2k), 15k below the final setting, and the
R7 submission ported to R8 (`round8/ports/bhavay_v2_r8.py`): 39.2k, worst session **-164.8k**, 3,840 fills (v1 11,671): the
sim reproduces why our R7 live PnL (52.8k) fell short of its sims.

Flow: v1 wins more customer flow than v3 in every check (C1 11.7k vs 10.7k fills, 41.6M vs 34.0M notional; C2 3,792 vs 3,158;
C5 5,010 vs 3,919). No penalties, no breaches, no halts anywhere.

What the numbers mean for the live 100 sessions: the per-session paired differences are ~4-10 se above zero on every data
set, every seat range and both half-life assumptions, so the ranking v1 > v3 > R7 bot is not seed luck. The LEVELS are not
a live forecast: the simulated rivals (R6-like engines + ported team bots) give far more impact to fade than a live field
may; live R7 the best PnL was 95.6k. Read the tables as "v1 is better than v3 by a wide margin under every condition we
can simulate", not as "v1 makes 400k".

## 6. Risks and what covers them

| risk | evidence / cover | residual |
| --- | --- | --- |
| live rivals fade too (less overshoot to take) | C5: with three v3 clones (tracker on) v1 still +72.7k and the only bot 1st x3 | a field of fast faders would shrink the intra-interval edge toward 0; it trades only when the gain beats fee + 3 bps, so it then stops, not loses |
| latency: live, our reaction to a rival push is ms, not 0 | gap trades are limit-priced (a late fill beyond 80 % of the gain is rejected, free); gap_k 0.4 is on the small side of the 0.3-0.5 optimum | not measurable in the fast sim; run 2-4 sessions of Kalp's real-time backtester (`round8/backtest/`, kalp_r8) before submitting |
| exchange disconnect above 500 messages / s | live-only guard (150 / 300 per sliding second), unit-tested; normal traffic ~10-40 / s | none known |
| half-life not halved live | C3 (kit values): +82.5k | the bot reads `impact_half_life` from the market either way |
| customers uninformed live | C4: v1 +5.4k (6/8 sessions > 0; over 100 sessions se ~0.6k), v3 -12.1k | thin margin in that (unlikely) case; R6 / R7 live customers matched the kit |
| customer roster reversed | not run here (Raj: floor_info / ratio gate shrink the signal) | |
| callback time | real-time demo at 320 RFQs: whole session, 0 penalties, 1 late message; sim timing on a loaded laptop: hedge 3.2 ms mean / 11 ms p99 (v3 0.3 ms), on_market ~5 ms | re-time on the live image (Python 3.12, numpy 2.3.5); pre-flight here ran on 3.13 / 2.2.6 |
| eligibility cliff (average PnL <= 0) | no losing average in any check; worst single session +84k except C4 | |

## 7. Reproduce

```
python -m round8.harsh.bench_h --bench @round8/harsh/vars_A.json --field r6like --gen r8train --sessions 8 --intervals 300 \
  --seed 70000 --workers 8 --quiet --opts '{"order_mode": "session", "seat_map": {...}, "live_open": true, "hl_mult": 0.5}' \
  --out round8/harsh/results/A_tune.json          # bench A; B = vars_B.json, seed 71000
sh round8/harsh/run_confirm.sh                     # C1-C5 (~3 h on 8 workers)
python -m round8.harsh.report_h round8/harsh/results/C1_fresh.json --r7proxy r7sub
PYTHONUTF8=1 python r8/r8_demo.py --bot round8/strategies/harsh_r8_v1.py --check-only     # pre-flight
python round8/harsh/test_rate_guard.py && python round8/harsh/test_live_path_v1.py
```
