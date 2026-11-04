# Round 5 (products P001-P300)

Organisers' kit: [`r5/`](../r5/) (unpacked 2026-11-04 from the drive zip; do not edit). Profiler: `python round5/analysis/profile.py r5`
(also runs on `r4` for comparison; JSON in `round5/analysis/profile_r5.json`, `profile_r4.json`).

## What changed from Round 4

| | Round 4 | Round 5 |
| --- | --- | --- |
| products | 200 (30 base, 170 formula) | **300 (50 base P001-P050, 250 formula)** |
| RFQs per interval (history) | 50 | **100** (demo default `--rfqs 100`) |
| formula depth | chains to P001-P030 | up to **12 levels**, median 6 base legs (max 39) |
| rand() terms | many | 50 rules; resolved settlement sd up to **2,150** (P154, P264), 635-952 for P136/P151 |
| limits | base 50 / 100; formula 5-25 / 10-50 | base 50 / 100; **131 formula products at 5 / 10** with penalties up to **1,835 per unit** |
| fees | 0.01-0.05 | 0.01 (base) to 0.05 (small-limit formula) |
| customer types | **given** in r4_participant.py | **not given** (starter has an empty `CUSTOMER_EDGE`) |
| formula gap (exchange - resolved formula) | sd median 0.41, phi 0.931 | **sd median 0.64**, phi 0.933 (half-life ~10 ticks) |

Same as R4: base products independent (cross-corr |max| 0.07), no session trend (variance ratio 1.02 at 10 ticks, 1.08 at 100;
EWMA momentum t +5.6 pooled but beta 0.1 per tick, tiny), 12 customers with equal shares, sizes 2/4/10, sides 50/50, hidden customer
limits 0.05-0.25 (abs), two-tier limits, 3,001 rows of history (300 intervals x 10 ticks).

## Customer types (to be decided; weak evidence)

30-tick fair-value markout, signed by the customer's side (+ = price moved the customer's way), t on the whole history (halves):
MW1V -3.1 (-2.7 / -1.6), XF7A -2.0, VN9G -1.7 (-1.1 / -1.4), EK6B -1.1, YK3S -1.1; UD5M +1.9 (+1.6 / +1.1), PG1H +2.1 (+3.0 / -0.2),
BL2Y +1.3 (+0.8 / +1.1), TC8R +1.3. **Calibration on R4, where the types were published:** the same test ranks two of three smart ids
first and second but puts two of three dumb ids near zero, and a normal id at -1.7. So the history barely identifies types:
use at most a small weight, and only for ids that agree across both halves (MW1V, VN9G dumb-ish; UD5M, BL2Y smart-ish).

## Starting point

`round4/final_submission/3089_round4.py` (gap book + funded rank-aware quoting, Harsh's engine), merged from `kalp_r4`. Every
teammate's R4 bot is in `round4/rivals_team/` (Harsh v1, Raj v3/v4/v5/v5.1/v6/hx/balanced, Bhavay bot/v2/v3) plus
`round4/strategies/` (Kalp v1-v3, iit_hybrid_v1). Porting needs: a generalised MODEL builder (Raj's `round4/v5/build.py` reads R4
files and the published types), and the bot's hard-coded 30 base / 200 caps replaced by sizes from MODEL.

## Search for a strategy that wins both PnL and notional (2026-11-04)

Tools: `round5/sweep.py` (solo, paired seeds), `round5/arena/arena.py` (shared sessions; one candidate + the other 9 ports + 13 rivals),
`round5/analysis/who_wins.py` (winners by price bucket). Run arenas with `OPENBLAS_NUM_THREADS=1`: multi-threaded BLAS in
parallel workers pushed calls past the 1 s limit (sequentially no call exceeds 10 ms).

- **Notional is concentrated**: product prices run 28-183,508; RFQs on products above 10k are 76% of all notional. Every RFQ fills
  (quotes through the exchange price are always inside the hidden limit); winners concede a median 22.8 per unit vs the exchange
  price on >10k products (1.6 on <100), i.e. ~0.2% of notional vs ~2%. Hedging there is free (fee 0.05 on prices of 17k-183k).
- **PnL is the gap book** (55-68k per session); customer fills cost 1-6k vs fair. raj_r4_v5 has the best book (68.4k).
- **Book settings sit on a plateau.** capacity is what binds (0.7 -> -15k). online=false and horizon 25 help on synthetic
  sessions (+3.4k / +1.2k; +18k over 50 intervals) but lose on the real holdout history (-4.7k / -1.9k): the synthetic
  generator has a fixed reversion speed, so the in-session estimate looks like noise there. Defaults kept.
- **Quote settings** (vs the 9 other ports, competitive, holdout + synthetic, 16 sessions each): default 1,560 points (volume 1st,
  orders 5th, PnL 4th-5th); kappa_o 0 or 0.3: 1,563 (PnL +190); more notional weight (kappa_v 3) 1,471; more spend 1,492;
  beat_z 0.5 1,543; less spend (0.15-0.25): notional falls to 2.9-3.2M and volume slips to 2nd-4th in synthetic, PnL place stays 3-4.
- Not achieved: PnL 1st and notional 1st together against these bots. raj_r4_v5 keeps volume 1st by a wide margin
  (3.4M vs <= 2.8M), but iit_hybrid_v1 / raj_r4_v6 make ~1.4k more per session.

## The real R4 field (official sessions, 2026-11-04) and what it means for R5

Data: `r4/official/sessions/` (one part of the organisers' split zip: 41 final_pnl, 32 exchange_prices, 56 rfq, 25 trades;
trades.csv holds EVERY team's trades). Live R4 sessions were **100 intervals** (1,004 price rows, 5,000 RFQs), not 10.

- **Replay of the real field** (`round5/analysis/r4_replay.py`): real prices, real RFQs, a field that quotes each RFQ's real
  winning price, official settlement prices. Validation: our submission replays at 116,248 vs 116,614 real per session
  (per-session corr 0.999), 904 vs 902 points.
- **We lost R4 on the book, not on volume** (we were 3rd on notional). Leaders' PnL ~245k/session with ~0 customer flow; ours 116k.
  Per session: our exchange book 174k before fees with 610k units traded and 17k fees; leaders ~245k with ~265k units and 7.5k fees.
- **Where the leaders' extra comes from**: positions x change of fair value (exposure to base-price moves) ~+120k/session for
  7669 and 5709, ~+7k for us; their gap-reversion PnL (~134k) is BELOW ours (164k). Their net base exposure is ~4.3x each base's
  limit (taken through formula products), unhedged.
- Signals found in the live sessions (none visible in the single R4 history): **base momentum** (EWMA sign bet +0.006-0.008 sd
  per tick, t +5.6 to +8.2 across 32 sessions, positive in 81-91%) and **informed flow** of the published smart/dumb ids
  (decayed side x type x size x loading: corr +0.086 with the next 50-tick base move, positive in every session; a base-only book
  on it makes +7.7k). No hidden rand information in exchange prices, no lead-lag (formula vs fair, base vs base, gaps vs bases).
  Momentum + flow explain part of the leaders' exposure (corr +0.13 / +0.22), not all of it.
- **Momentum patch** (`round5/momentum_patch.py`, Raj-family bots): R4 replay raj_r4_v5 150.5k -> 163.5k (mom_hl 50, mom_beta 0.1),
  submission 116.2k -> 126.1k and **902 -> 967 points**. Larger weights hurt. The calibrated flow term in the bot hurt (needs work).
  Offline leader-style policy (`round5/analysis/leader_policy.py`): gap-only 155k, + momentum + small flow 175k; leaders 240k.
- **The R5 sim overstates book PnL ~2.5x** (synthetic gaps are independent; real ones are linked) and has no momentum: judge books
  on real data only.
- R5 candidate: `round5/strategies/iit_r5_mom.py` = R5 port of the submission + momentum (mom_hl 50, mom_beta 0.1); R5 pre-flight passes.
  Open for R5: R5 customer types are not published (the flow signal needs them); momentum in the R5 history is t +5.6 (R4 history +4.1).

## Decision (2026-11-04): submission `round5/final_submission/3089_round5.py`

= `round5/strategies/iit_r5_mom.py`: the R4 submission (iit_hybrid_v1) ported to R5 + base momentum (mom_hl 50, mom_beta 0.1,
flow term off: R5 customer types are not published). Best candidate on the replay of the real R4 field: 967 points vs 902 real
(raj_r4_v5 + momentum + small flow: 934; our real R4 submission: 904). Full 100-interval R5 demo: +473,831, 9,811 orders,
229M notional, 0 penalties, 0 rejects, 0 late messages; pre-flight passes (3 warnings: deliberate through-market quotes).
Not achieved: the R4 leaders' book (~240k vs ~170k for ours): ~120k/session of their PnL is exposure to slow base-price
drifts that momentum and informed flow explain only in part.
