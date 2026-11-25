# E17: live-session ideas L1-L7 on the top R8 bots (2026-11-25, started 20:50 IST)

Source findings: `round8/LIVE_SESSIONS_ANALYSIS.md` (E13, R7/R6 organisers' logs). Bases: the E14 top bots
(`round8/results/bt_e14_full.md`): raj_v3 (1st, 5,000 points, 261.4k, 8,542 orders), best_r8_qa3, best_r8, harsh_v1.
Ideas stage 1 was stopped and stage 2 was cancelled (parent session, 20:52), so there is no E16. Stage-1 evidence used here rather than
re-tested: S7 (limit room for customers) −18k to −43k, S1 (small-RFQ bonus) −18k (`round8/results/ideas/bt_e15a_pairs.md`).

## Implementation

`round8/strategies/make_live.py` patches the parents with exact anchors (each asserted once) and writes
`round8/strategies/best_r8_live.py` (best_r8 = harsh_r8_v1 + q_alpha 2.0; q_alpha 3.0 = best_r8_qa3) and
`round8/strategies/raj_r8_v3_live.py`. Every option is OFF by default.

- **Defaults are identical to the parents.** `round8/analysis/live_check.py` ran parent and live file on the same 30-interval
  fast-sim session (seed 919000). PnL matched to the cent and every summary field was equal, for both bots.
- Every option ran with 0 internal errors. Its counters (`lv_n`) show it was active.
- Pre-flight (`r8_demo.py --check-only`) passed for both files: `round8/results/live/preflight_*.txt`, the same 255
  money-losing warnings as the parents.
- 12-interval real-time smoke test with 10 option variants (`round8/fields/bt_e17_smoke_all.json`): all 23 connected; no
  stops, halts or slow warnings; tick lateness p50 8 ms.

Elapsed time in the interval (L4-L6) comes from the exchange's clock live (`closes_at`). In the simulator it is price rows
(0.5 s each), counted by the bots' existing clock-move detector in `_observe`.

| idea | source finding (LIVE_SESSIONS_ANALYSIS.md) | option(s) | implementation | tested on |
|---|---|---|---|---|
| L1 refuse / widen smart customers | R7 5709 (1st on PnL) filled 3 smart RFQs a session of 13.5k; dropping our smart fills was points-neutral on our R7 row (+9.3k PnL, −26 % flow) | `smart_off`, `smart_add` (bps), `smart_x` 0.54 | smart = roster accuracy ≥ 0.54 (EL5P, WL2X, HL4I). `smart_off`: value −1e9 (never quoted). `smart_add`: value − x bps (wider) | L1off; L1w = 10 bps |
| L2 7882-style fill selection | 7882's fills mark out ~+12 bps better than ours in every customer type (normal +9.0 vs −3.1): it fills the side that agrees with its own view | `l2_neg`, `l2_cut` | `l2_neg`: value += (l2_neg − 1)·min(alpha, 0), so a fill against our expected move is weighted harder (on top of q_alpha). `l2_cut`: refuse fills with alpha < −cut bps | L2a = l2_neg 2; L2c = cut 10 bps |
| L3 size-aware edges | median winner gives −57 bps on size-2 dumb RFQs vs −33 on size 10; orders points cheapest from size 10 | `l3` = (s2, s4, s10) bps | added to the fill's value | L3 = (−6, 0, +4) |
| L4 smaller exchange orders over the interval | our R7 orders were the largest (7.2 lots mean, 3.5 bps walk); 5709 1.6 lots, 1,000 orders an interval, 1.3 bps | `l4_lots`, `l4_max_sec` 2.5 | the book sends ≤ l4_lots per product at the open. The rest goes l4_lots per later price row, each chunk re-priced at the current screen with the book's edge (known own + rival impact is a cost): sent only while it still pays, dropped after 2.5 s. Its limit room stays reserved until sent or dropped. A fixed-limit version lost heavily in the smoke run (later chunks paid the stacked rival impact), so it was replaced | L4 = 8 lots |
| L5 follow the first wave | 7882's 0.25-0.5 s wave earned 48 bps of alpha per notional (paying −18.6 bps impact) | `l5_hold`, `l5_row` 1, `l5_min_bps` | hold back l5_hold of each book order. On row 1 (0.5 s), send it (re-sized by the edge at the current screen) only if the rivals' tracked impact since our book pushed the product our way by ≥ l5_min_bps; otherwise drop it | L5a = hold 0.4, push ≥ 0; L5b = hold 0.4, push ≥ 2 bps |
| L6 no late exchange trades | R7: our trades after 1 s were worth −5.1k a session (2-3.5 s: −7.9k); harsh_v1's 2-3.5 s bucket −3k | `l6_sec` | no intra-interval gap trades after l6_sec s (the safety trim stays) | L6 = 2.0 s (best_r8 only: raj_v3 has gap_k 0) |
| L7 fades vs follows | R6 8511 earned +160k prem by fading; harsh_v1's intra-interval trades earn ~+200k with positive prem at 0.25-1 s | `l7_fade`, `l7_follow` | a gap trade is a fade when the screen's gap to fair (in the trade's direction) is ≥ half its gain; its size is × l7_fade, others × l7_follow | L7 = fade × 1.5, follow × 0.5 (best_r8 only) |

Not added: the analysis has no more numbers-backed levers that stage 1 did not already cover. The inventory skew was tested
in E13 (no gain), the close in S6, and limit room in S7 (it loses).

## (a) Fast simulator (running)

- Design: `round8/analysis/ideas_fast.py`, via `live_fast.py` with new seeds. The candidate plays alone against fixed rivals
  (raj_v3, harsh_v1, bhavay) plus the mixed6 crowd, and is paired with its own default on the same seeds.
- Sessions: synth = train-half synthetic 400-interval sessions (seeds 910000..); holdout = the real held-out half
  replayed (139 intervals, seeds 915000..). 100 seeds each.
- Plan: `round8/analysis/live_plan.json`, 20 variants (B = best_r8: base + 10 ideas; R = raj_v3: base + 8), 4,000 sessions,
  20 CPUs.
- Output: `round8/results/live/fast_report.md` gives the mean paired PnL difference, se, t, x fills (= orders), x notional,
  the R7-row PS points proxy, P(PnL < 0) and internal failures.

Results: _pending (88 s per synth session on 20 workers: ETA ~00:30 IST 26 Nov)._ Interim:
`docker run --rm -v $PWD:/work -w /work imc-r8-sim python round8/analysis/live_fast.py report --plan round8/analysis/live_plan.json --out round8/results/live/fast.json`

## (b) E17 real time (queued in the same pipeline)

`round8/backtest/remote/e17.sh`, launched 21:00 IST with `setsid nohup`, log `round8/results/bt_e17.log`. It runs these steps in order:

1. The fast simulator above.
2. **Selection by a rule fixed before the results** (`round8/analysis/live_select.py` →
   `round8/results/live/e17_selection.md`, `round8/fields/bt_e17.json`):
   - An idea is promising if its paired PnL t ≥ 1 on synth and t ≥ −1 on the holdout.
   - Or if the points proxy gains ≥ 25 on both scenarios with no PnL loss (t ≥ −0.5 on both).
   - At most 6 ideas, ranked by t(synth) + t(holdout). A bot with ≥ 2 promising ideas whose options do not overlap also gets
     their union (B_LC / R_LC).
   - If nothing qualifies, the 2 best go in as exploratory controls.
3. The field: bases best_r8, best_r8_qa3, harsh_v1, raj_v3 (bases run from the `_live` files with defaults, which are identical
   to the parents) + the selected ideas, ≤ 10 candidates, + 6 crowd + impact dealers to 23.
4. A 12-interval real-time smoke test of that field (abort on any stop or failed connection), then a wait until no
   bt_bt_* containers run.
5. 100 sessions, 5 at a time, seeds 920000.., hidden `{"IMPACT_CAP": [0.002, 0.010]}` (live R7 fit), kit half-lives. Chunks of
   20 with paired tables after each.
6. Outputs: `round8/results/bt_e17_pairs.md` (each variant vs its own base: B_* vs best_r8, R_* vs raj_v3),
   `bt_e17_full.md`, `bt_e17_report.md`, `bt_e17_decomp.md`.

ETA: fast sim ~3.5 h (done ~00:30 IST 26 Nov), then 100 sessions × ~35 min / 5 ≈ 12 h: **E17 ends ~12:30-14:00 IST 26 Nov**;
first paired table (20 sessions) ~03:00 IST. Progress: `round8/results/bt_e17.log`.

## Verdicts

_To be filled in from the fast-sim report and E17._
