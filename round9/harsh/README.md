# Round 9: harsh_r9_v1 (branch `harsh_r9`, 2026-12-02)

`round9/harsh/harsh_r9_v1.py` (built by `make_harsh.py` from `harsh_body.py` + training-half constants). Not the submission file yet
(`round9/final_submission/3089_round9.py` is still raj_v3).

Branch `harsh_r9` = `kalp_r9` + `raj_r9` + `hem` merged (there is no `hem_r9` branch on origin; Hem's R9 bots are on `hem`, `round9/hem/`).

## 1. Where we start

- **R8 (submitted raj_v3): 6th on the round, 2,682 points** (`r8/scoring.csv`; the `scoring (1).csv` sent with the task is this same
  table). PnL 135.8k (rank 7, 1,366 points), notional 16.4M a session (rank 5, 853), orders 2.9k a session (rank 10, 463).
  Cumulative after R8: 5th, 11,122 (4th 2792 12,333; 1st 7882 14,750).
- **Live R8 logs (12 sessions, `round9/results/live8_*`)** show where the points went:
  - our customer flow lost 44 bps of its notional (-56k a session): edge -31 bps and **-13 bps of move: our fills were on the wrong
    side of our own signal (-15 bps of our alpha)**. 7882 lost 8.5 bps (+19 bps of alpha on its fills), 7669 32, 5709 34;
  - live clearing edges by notional: under 400 about -200 bps (median), 400-1,600 -70 to -105, 1,600-6,000 -31 to -55, over 6,000
    -22 to -29. Small orders cost ~4 currency each to win live (more than our backtest fields suggested, -45 to -87 bps);
  - our exchange book earned 182k (7882 270k, 5709 275k).
- **R9 local tests (Kalp's 12-session team field, `round9/results/bt9_team_report.txt`, the image of the task):** own_base 1st (3,790;
  5.9k orders a session at no PnL cost vs raj_v3), raj_c4s 2nd (3,424), raj_v3 16th (1,226).

## 2. What the bot does

Plumbing (fair fit, signal, limit accounting, exchange book) is Kalp's `own_body.py` math, unchanged apart from a 0.95 book cap.
The flow engine is new:

1. **Rival curve per notional bucket** (8 log buckets, 300 ... 20,000): the best rival edge is learned per bucket with a shared
   shift on our alpha (rivals that price the signal bid deeper where it favours the dealer) and on the customer class, and an
   empirical residual curve per bucket. Prior centres = the live R8 clearing edges. Small and large orders are never pooled.
2. **Rank controller.** Every customer result names its winner, so the bot counts every rival's fills and notional in the session.
   V_order (currency per fill) and V_vol (bps of notional) = the PS points that one more fill / one more unit of notional adds to
   our smoothed expected rank, divided by a points-per-PnL rate (`pts_per_k` 30 points per 1,000; the live R8 table gives 8-29 near
   our PnL). It buys where a rank is within reach and stops paying where we lead or no rank is near. On the live R8 table it would
   pay $2.5-8 per order and 11-27 bps of notional; on a field like Kalp's it must beat own_sel / own_flow (~7k orders).
3. **Spend brake**: expected flow cost (edge + alpha) <= 35 % of the session's gross PnL + 25 an interval.
4. **Room by value per share of the limit**: a 2-lot order on a 100-lot product is cheap room, a 10-lot order on a 10-lot formula
   product (the top 6 % of orders by notional, 55 % of all notional) is not.
5. **Alpha in full, small relief** (5 bps at the limit): no selling into our own signal to make room.

Training-half only: roster (intervals 1-145), leg vols (1-150), settlement rules (kit). The held-out half is not read.

## 3. Test (real-time backtester, 8 sessions, 2026-12-02)

**Setup.** `round8/backtest/backtest.py run --round r9 --field round9/harsh/bt9_harsh.json --sessions 8 --seed0 990000`
(fresh 400-interval sessions; laptop Docker, 2 sessions at a time). The field is Kalp's 12-session team field
(`round9/fields/bt9_team.json`) with three slots changed: raj_learn -> `harsh` (default, pts_per_k 30), hem_v1 -> `harsh_pnl`
(pts_per_k 60), hem_v3 -> `harsh_flow` (pts_per_k 18). All other 20 bots are as in Kalp's field (raj_v3, raj_c4s, raj_fade,
hem_v2, own_base / own_sel / own_flow, deepO / deepV, pnl1, gapper, crowd0/1/3/4, impact01-05).

**Health.** The first two sessions started at the same moment and 12 bots missed the 10 s start-up limit; two later sessions
lost one rival each. All four were moved to `out/bt9_harsh_excluded/` and their seeds re-run one at a time, staggered.
Final set: 8 sessions, every bot connected, no stops, no halts (impact fillers halt by design). Reaction p50 ~550 ms for the
own_body-plumbing bots and ~1.45 s for raj / hem bots (laptop; Kalp's workstation: 60 / 450 ms). own_base / raj_v3 PnL is 1.05
here and 1.07 on the workstation, so the comparisons hold on this machine; absolute PnL is lower than on a fast machine.

Files: `results/bt9_harsh_report.txt` (field table, health), `results/bt9_harsh_eval_*.txt` (paired + live-like),
`results/decomp_8.txt` (customer / exchange split), `results/size_split_8.txt` (by order size).

### Local field (PS points, 23 bots, 8 sessions)

| bot | mean PnL | orders / session | notional / session | points | P(1st) |
|---|---:|---:|---:|---:|---:|
| own_base | 47.1k | 5,242 | 24.9M | 3,790 | 0.28 |
| harsh_flow | 45.2k | 5,887 | 20.8M | 3,726 | 0.18 |
| harsh_pnl | 72.6k | 3,254 | 12.7M | 3,710 | 0.21 |
| **harsh** | **62.0k** | **3,808** | **17.1M** | **3,703** | 0.19 |
| raj_v3 (R8 submission) | 44.7k | 1,584 | 9.4M | 1,888 (10th) | 0.00 |

The top four are within 90 points; the bootstrap bands (p5-p95 ~3,050-3,950) overlap completely.

### Paired, same seeds (per session; t over 8 sessions)

| harsh minus | PnL | orders | notional |
|---|---:|---:|---:|
| raj_v3 | +17.3k (t +1.4, ahead 6/8) | +2,224 (t +4.1) | +7.7M (t +3.4) |
| own_base | +14.9k (t +1.7, ahead 6/8) | -1,434 (t -2.2) | -7.8M (t -3.5) |
| harsh_pnl | -10.6k (t -3.1) | +554 (t +1.1) | +4.4M (t +1.8) |

### Price paid by order size (edge vs the screen price, per session)

| bot | < 400: fills, $/fill | 400-1.6k | 1.6k-6k | > 6k: fills, $/fill |
|---|---|---|---|---|
| harsh | 834, 3.76 (-160 bps) | 1,239, 5.46 | 1,066, 8.43 | 669, 19.40 (-10 bps) |
| own_base | 962, 5.31 (-234 bps) | 1,856, 8.25 | 1,516, 12.84 | 908, 32.87 (-16 bps) |
| raj_v3 | 13, 1.76 | 297, 5.47 | 885, 12.65 | 390, 37.93 (-24 bps) |

The per-size learner works as intended: harsh pays 29-41 % less per fill than own_base in every bucket and half of raj_v3's
price on large orders; raj_v3's floor keeps it out of small orders almost completely (13 a session).

### Live-like points (R8 live table, our row = raj_v3 live; others' PnL x 1.0 / 1.15 / 1.3)

Flow shares carry over as share changes of the live R8 pool. Three ways to carry PnL over (`eval_h.py --transfer`):
*ratio* (live = 135.8k x candidate / raj_v3; scales flow costs ~3x), *x2.1* (live = 135.8k + 2.1 x the local difference: live
R8 vs this laptop, raj_v3's book is 182k vs 85.5k and its flow cost 56k vs 26.8k, both ~2.1x), *add* (local difference as is).

| bot | local field | live, ratio | live, x2.1 | live, add | mean | worst regret |
|---|---:|---:|---:|---:|---:|---:|
| **harsh** | 3,703 | 3,800 | **3,616** | 3,414 | **3,633** | **160** |
| harsh_pnl | 3,710 | **3,960** | 3,582 | 3,223 | 3,619 | 268 |
| own_base | **3,790** | 3,585 | 3,585 | **3,491** | 3,613 | 375 |
| harsh_flow | 3,726 | 3,491 | 3,491 | **3,491** | 3,550 | 469 |
| raj_v3 | 1,888 | 2,307 | 2,307 | 2,307 | 2,202 | 1,902 |

P(harsh > raj_v3, live-like) >= 0.99 under every transfer. P(harsh > own_base) = 0.74 (ratio) / 0.61 (x2.1) / 0.31 (add).

### What the test supports

- **harsh_r9_v1 beats raj_v3, our R8 submission, clearly**: +2.2k orders (t 4.1) and +7.7M notional (t 3.4) a session with PnL
  +17k (t 1.4); +1,100 to +1,500 live-like points, P >= 0.99 under every transfer.
- **Against own_base it is a statistical tie on points with a different trade-off**: +15k PnL (t 1.7), -1.4k orders, -7.8M
  notional. Which wins depends on how the live field values PnL vs flow; harsh has the best mean and the smallest worst-case
  regret over the four views, so it is the robust choice, not a proven winner. Separating them needs ~4x more sessions
  (the workstation, not this laptop).
- **pts_per_k 30 stays.** 60 (harsh_pnl) gains PnL (t 3.1) but loses flow; it is best only if live PnL scales ~3x, worst if it
  does not. 18 (harsh_flow) is worst on the live views.
- **Eligibility**: harsh's mean PnL 62k (se 19k) on a slow machine; no session-level failure. Realised flow cost (edge + move to
  settlement) 34k a session vs own_base 113k.

## 4. Risks for the live round

- **Eligibility (mean PnL > 0).** The spend brake caps the expected flow cost at 35 % of the session's gross PnL + 25 an
  interval, so if the book earns little live the bot buys less flow on its own (in the test it fired in low-PnL stretches,
  down to 0.1).
- **The field is not the live field.** The local field is our own team's bots plus crowd / impact fillers; live R8 had 22
  other teams with different flow appetite. The live-like table re-scores every bot on the R8 live table (others' PnL
  x 1.0 / 1.15 / 1.3), but that transfer assumes our share gains carry over. The rank controller reads the live field
  itself (every result names the winner), so it does not depend on our guess of the field.
- **Bidding wars.** If several teams buy flow at any price, the controller sees no rank within reach and stops paying
  (V_order and V_vol fall to their floors); it cannot be dragged into a war.
- **Roster drift.** The roster is the training half's estimate (shrunk); the bot keeps learning each customer online.
  Live customers have matched the kit roster in every round so far.
- **Timing.** This laptop reacts in ~550 ms (Kalp's workstation ~60 ms, same plumbing as own_base); all bots share the
  machine, so the comparisons hold, but absolute PnL is lower than on a fast machine.
- **Announced events / uninformed customers** were not tested separately here.
- **Controller jitter.** V_order / V_vol jump between their floors and caps from one status line to the next (the rank
  marginal is sharp when rivals cluster); an EMA over ~20 intervals is the obvious next change, untested.
- **The live-like estimate** carries our share gains into the R8 field as if rivals kept their R8 behaviour; the three PnL
  transfers bracket the answer but do not remove that assumption.
