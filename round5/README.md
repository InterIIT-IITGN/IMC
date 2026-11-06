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

## Update (2026-11-05): quoting budget spend_fraction 0.4 -> 0.55

Why the leaders' book could not be copied (scripts in `round5/analysis/`):
- The 5 top R4 PnL teams hold the same positions 94-99% of the time; ours match them 72-76%.
- Their extra PnL is exposure on bases and depth 1-4 products. They are at the limit 96% of the time (we are at 30%).
- No observable input reproduces their rule beyond 77% (`leader_wide.py`). Ruled out, all on the real sessions:
  - a static or history-based drift bet;
  - customers who know settlement;
  - rand() being priced into exchange prices;
  - per-product reversion speeds;
  - latency trading;
  - hysteresis;
  - richer gap predictors.
- Rules that lose money or add only noise:
  - a strong typed-flow term (`flow_book.py`);
  - an aggregate-demand term;
  - base amplification.

Points, not the book: the R4 field has 23 teams. Order and notional points are rank steps:
- first in orders is worth +83;
- first in notional is worth +79;
- our customer fills cost about -48k per session vs the exchange (`cust_cost.py`, spread evenly over customers: price, not
  adverse selection).

R4 replay of iit_hybrid_v1 + momentum (the R5 submission's quoting config):

| spend_fraction | PnL | orders | notional | points |
|---|---:|---:|---:|---:|
| 0.4 | 126.0k | 779 | 7.31M | 967 |
| 0.5 | 116.1k | 922 | 8.35M | 1068 |
| **0.55** | 111.5k | 980 | 8.79M | 1068 |
| 0.6 | 107.1k | 1046 | 9.27M | 1047 |

0.55 is first in orders and notional with margin: at about 8.0M notional, first place is lost. It costs no PnL points vs
0.5, since 109-117k is one PnL band. The submission now uses 0.55.

## Why official PnL is far above local tests (2026-11-05, `round5/analysis/local_vs_official.py`)

Official sessions are freshly generated price paths, not windows of the published history. In R1 their statistics match the
history: A tick sd 0.31 vs 0.34, B-2A gap sd 0.085 vs 0.091, phi 0.92 in both.

**The main cause is session length.** Live R4 sessions were 100 intervals. Our sims, arenas and replays defaulted to 10, and
the kit demo defaults to 12.

R4 ladder (the real R4 submission, 22 sim rivals, 16 seeds, PnL per session):

| setup | PnL | fills | notional |
|---|---:|---:|---:|
| synthetic, 10 intervals | 15.6k | 198 | 1.37M |
| synthetic, 100 intervals | 157.9k | 3,189 | 22.5M |
| history replay, 10 intervals | 12.5k | 96 | 0.61M |
| history replay, 100 intervals | 130.0k | 3,121 | 21.3M |
| official R4 | 116.6k | 792 | 7.85M |

- **Fills grow 16x for 10x the length.** The quote budget is a share of profit already earned, so quoting behaviour also changes
  with length. A 10-interval test mis-ranks quoting settings, not only PnL.
- **R3** fits the same pattern: the sim gave 250-380 per 10-interval session against an official 3,947. No session files exist
  for R3, so this is inference only.

**Second cause: the sim field is too weak.** At 100 intervals the sim gives us 4x the real fills (3,189 vs 792) and 3x the
real notional. Synthetic prices also overstate the book (158k vs 130k on the history).

**Calibration standard:** use the real-R4 replay (`round5/analysis/r4_replay.py`). It is within 0.3% of the official result.

**Changed:** the R5 sim default is now `INTERVALS = 100`, and the arena inherits it. Holdout replays stay capped at 59
intervals, so compare PnL per interval across lengths.

## Update (2026-11-07): learning from wins (shade) + rank_target 1.6 -> 0.9

On the real-R4 replay we paid **18.6k per session more than the field's winning price** (median 21 bps past it, every price
band; the field conceded 48k on the same RFQs, we conceded 65k). The bot learned only from losses. Added:
- `shade_win` 0.3 / `shade_loss` 0.3: each win cuts that product's subsidy by 30% (floor 0.2), each loss restores it by 30%;
- `rank_target` 0.9 (was 1.6): the subsidy stays fully on only while we trail 0.9x the best rival's orders or notional.
  Against the real field our ratio ends at ~1.0, so 1.6 was never reached and the bot always paid the full cap.

Replay tools added to `round5/analysis/r4_replay.py`: an overpay meter (per session, vs the field's winning price) and
`--field-boost X` (every real winning concession scaled by 1 + X: a stand-in for a stronger R5 field; rivals' totals stay real).

| R4 replay points | real field | field 1.5x | 2x | 3x | PnL (real) |
|---|---:|---:|---:|---:|---:|
| previous (spend 0.55) | 1047 | 842 | 767 | 732 | 107.3k |
| **shade + rank_target 0.9, spend 0.55 (submitted)** | **1068** | **904** | **787** | **732** | 112.5k |
| same, spend 0.50 | 1068 | 863 | 787 | 716 | 115.3k |
| low spend 0.05 (robust, PnL-first) | 954 | 889 | 856 | 798 | 166.4k |

PnL is higher than the previous bot in all 8 sessions on both the real and the 2x field. Tuned on the same 8 sessions it is
scored on, so the size of the gain may be partly overfit. Not adopted:
- **in-session fallback** to low spend when far behind (`round5/r4test/hybrid_v1_mom_shade.py`, `fb_*`): our lead ratio
  starts at zero and only separates real from strong fields near interval 50, too late; it loses 96 points at 1.5x;
- **customer types** (`round5/strategies/iit_r5_shade_types.py`, the 7 ids with |t| >= 2.3, see `R5_THESIS.md`): on the R4
  replay realistic inferred labels add +1.6k PnL and no points; wrong signs cost -5.8k and 17 points.

R5 checks (100 intervals): demo +484,294 (prev +473,488), 9,700 orders, 0 penalties / rejects / late; arena all 2000 points
(rivals too weak to separate bots), PnL 510k vs 448k.
