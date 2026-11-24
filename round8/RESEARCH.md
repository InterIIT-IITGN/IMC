# Round 8 research (2026-11-22, branch `raj_r8`)

Kit: `r8/` (Drive zip 2026-11-20). Rules of Rounds 6-9 unchanged; the kit's code (`r8_exchange.py`, demo, starter,
hidden-config stand-ins) is byte-identical to R7 apart from names, data and the RFQ cap. Live: P = 2,500; assume 100
sessions as in R7 (the kit still says 1,000).

Scripts: `round8/analysis/compare_rounds.py` (R7 vs R8, every section), `horizon_check.py` (customer horizon and accuracy
per data half), `event_foresight.py` (do customers foresee events).

## What changed from R7

| | R7 | R8 | Consequence for the bot |
| --- | --- | --- | --- |
| Products | K001-K300 | **M001-M300** | new RULES / VOL / ROSTER blocks (R7 bots would see no formulas and no known customers) |
| RFQ cap | 280 (mean 137 / interval) | **320 (mean 168)** | +23 % flow and signal; timing checked at 320 (pre-flight) |
| **Customer horizon** | 4 intervals | **6 intervals** (peak at exactly 60 rows, in both halves) | `horizon` 4 -> 6 everywhere (signal decay, customer scoring, gate, sim) |
| Customer notional / interval | 437k | **739k** | formula prices up to 12,310 (R7 6,926) |
| **Fee** | 2.0 bps | **2.5 bps** | book needs a bigger expected move per lot (read from `fee_rate`) |
| **Impact half-life** | indep median 11.2 s, formula 10.3 s | **indep 16.8 s, formula 15.9 s** | impact lasts ~1.5x longer (0.81 left after one 5 s interval): pushed screens stay away from fair longer |
| Liquidity | indep 3,160-17,500 | indep 2,790-21,200; formula median 10,000 (R7 8,335) | read from `liquidity` |
| Formula depth | max 8 | max 7 (d1 130, d2 55, d3 33, d4 14, d5 11, d6 6, d7 1) | |
| Expanded weight sum | max 61 | **max 97.9** | bigger leg exposure per formula unit |
| Formula limits | median 5 / max_risk 15 | median 15 / 45 (d1 25, d2 10) | a little more room |
| Penalties | breach max 69, max-risk max 346 / unit | **breach max 123, max-risk max 615 / unit** | max-risk safety matters more |
| Groups | weight sum max 39.8 | **max 100.8** | some groups bind fast |
| Events | 6, mean_abs 1.16-1.45 % | 7, **mean_abs 0.53-1.48 %**, one realised -3.2 % | same structure (10-interval windows, independent products only) |
| Prices | random walk, interval sd 105 bps | random walk, interval sd 105-110 bps, no drift (t -0.08) | same generator |
| Formula gap | 1.7 bps | 1.8 bps, same AR | below the fee: no arb |

## Customers (agreement of side with the 6-interval fair move)

| type | id | train half (1-150) | held-out half (151-300) | all |
| --- | --- | ---: | ---: | ---: |
| smart | EL5P | 0.577 | 0.560 | 0.568 |
| smart | WL2X | 0.565 | 0.568 | 0.567 |
| smart | HL4I | 0.548 | 0.563 | 0.556 |
| dumb | FI8G | 0.435 | 0.448 | 0.441 |
| dumb | MH8G | 0.440 | 0.443 | 0.441 |
| dumb | WC5L | 0.466 | 0.441 | 0.454 |
| neutral | KY0S 0.519/0.500, XA9V 0.515/0.504, VC9Y, QN1N, MF4H, MM8M | ~0.5 | ~0.5 | |

- Same structure as R6 and R7: 3 smart, 3 dumb, 6 neutral, pure sign model; R8 smart customers are a little stronger
  (0.556-0.568 vs R7 0.536-0.561). Stable across halves.
- The bot embeds the TRAIN-half roster (`round8/port_r8.py`: RFQs of intervals 1-144 so the move ends in the train half):
  EL5P 0.576, WL2X 0.567, HL4I 0.547, KY0S 0.522, XA9V 0.515, VC9Y 0.507, QN1N 0.502, MF4H 0.499, MM8M 0.471, WC5L 0.465,
  MH8G 0.441, FI8G 0.431. Two neutral ids (KY0S, MM8M) sit 2-3 se from 0.5 on the train half and at 0.500 / 0.506 on the
  held-out half: sampling noise.
- Signal: aggregated accuracy-weighted flow vs the fair move: corr 0.070 at 5 intervals (R7 0.061).
- **Events are not foreseen** (`event_foresight.py`): on the 20 informed RFQs whose 6-interval move changes sign when the jump
  is added, sides agree with the move WITHOUT the jump 65 % of the time (with it 35 %). As R6 (round6/LIVE_FACTS.md).

## What the team learned in R7 (the bots this round starts from)

Details: `round7/harsh/README.md`, `round7/claude/README.md`, `round7/experiments_log.md` (E50-E64), CLAUDE.md.

1. **Sayeed's architecture wins** (screen-priced book: each interval, trade every product by liquidity x (expected gain from
   the SCREEN - fee) / gamma, limit-priced; robust fair from all 300 screens; budgeted flow). Kalp's older engine pays
   ~237k of impact a session in a crowd and sits at the eligibility cliff.
2. **The race to the exchange decides the book's PnL.** Real-time runner: the first Sayeed-design bot in connection
   order made 55-60k / 100 intervals, the others 4-5k (E58). Seat order is not ours to choose.
3. **The signal gate is what makes a bot safe when it is not first.** It compares what the RFQ signal predicted `horizon`
   intervals ago with what the legs did from the price this bot saw; behind faster bots the realised share is 0.1-0.3, and
   the gate shrinks the book. Gate off (Bhavay_r7_v2): best when first, −24k to −34k when behind. Harsh's ratio gate
   (harsh_r7_v2) starts open and follows crowding within ~20 intervals.
4. Book settings from Akshit's tuning: inventory skew in the book (15-20 bps), gap weight 1.25-1.5 (fade pushed screens;
   >2 is dangerous), limit share 0.8, cap 0.99.
5. Flow: Harsh's rival-aware budget (every customer result names the winner) wins volume and orders without letting flow
   push PnL negative (cost capped at 0.6 x positive running profit + 5 / interval).
6. Insurance noted in R7 (E61): a weaker roster prior costs ~10k when the kit customers hold and gains ~61k if they are
   reversed. Customers held between kit and live in R6.
7. R7 final submitted from the repo: `round7/final_submission/3089_round7.py` = kalp_harsh_r7 (Harsh fast + quote skew 20 +
   later close, t-gate on). Later candidates (not the submission): harsh_r7_v2 (ratio gate), claude_r7_v2, Bhavay_r7_v2.

## Findings from the R8 arena (details and every table: `round8/raj/README.md`)

The team's R7 bots were ported to R8 unchanged in code (`round8/port_r8.py`) and played in a 23-team R8 arena
(`round8/arena8.py`: our slot + Harsh v2 / claude_v2 / Sayeed ports + 19 rivals modelled on the R6 live table; PS points).

1. **The R8 signal is much richer.** The R7 final makes ~160k a session in the R8 arena (R7 arenas: 50-60k): horizon 6,
   +23 % RFQs and stronger smart customers. Rivals built on Kalp's older engine make 40-67k at best, so 1st place is decided
   among screen-priced (Sayeed-design) book bots, and the race to the exchange decides it: the first such bot in a session
   makes 400-600k, the others 20-300k.
2. **How the race is modelled changes the answer.** With the call order reshuffled every 0.5 s row, the bot with the gate
   off wins (Bhavay_r7_v2 223k vs the R7 final 160k). Live, each bot has its own runner process and the exchange
   broadcasts in connection order (random per session), so the order is fixed within a session. With that order
   (`order_mode` "session") and with our seat always last, gate off is the WORST (−32k vs the ratio gate, losing sessions).
3. **Best gate: Harsh's ratio gate with a floor.** Ratio gate > t-gate (+21-22k) > off (+32k) in both fixed-order tests;
   a floor of 0.5 adds +10.8k (session order) and +12.4k (always last), +1-4k with balanced seats.
4. **R7 settings that carry over:** Akshit's book settings (gap weight 1.5, book skew 20, limit share 0.8, cap 0.99), Kalp's
   quote skew 20 and close over 3 intervals (+13k on Harsh v2). Retry of missed book lots: worth nothing (+0.7k), so the
   faster build without it is used.

## The baseline (2026-11-23): `round8/final_submission/3089_round8.py`

Kalp's fast build of the R7 final + Akshit's book settings + Harsh's ratio gate + a gate floor 0.5 scaled by the signal's
information (new: measured from the fair one interval before the RFQs arrived, so crowding leaves it at 1 and uninformed
customers take it to 0). Live-like race order 138k vs R7 final 112k; always last 102k vs 89k; no penalties, no losing
session. Pre-flight passed; real-time 320-RFQ demo clean.

## Open questions / next tests

- Uninformed customers (the floor must switch off with the information) - running.
- Balanced-seat knobs: roster band (uninformed ids at 0.5), book gamma 1.2 / 2.0, book skew 15, retry - running.
- Confirmation on data never used for tuning: fresh seeds of the full-history generator, the real held-out half.
- Stress: `sayclone` field (every book rival runs a Sayeed-design bot), customer limits other than 3-25 bps (hidden live),
  impact cap x0.5 / x2.
- Live unknowns the sim cannot settle: the real race order and speed, the live customers' limits, how many teams run a
  screen-priced book in R8.

## Raw outputs

`round8/analysis/outputs/`: R7 vs R8 comparison (all sections), horizon check by half, event-foresight test.

## Final (2026-11-24)

The submission is v3 (`round8/raj/README.md` FINAL STATUS). The decisive finding came late: live, every dealer's
`on_market()` sees the interval-boundary prices and rivals' book trades arrive afterwards as separate impact-only price
updates (`rfq/runner.py` `accept_market`). Our simulator showed later seats the earlier seats' trades, which flattered
the baseline from late seats. With the live semantics, tracking the rivals' impact (price updates without a clock move)
and removing it before the fair fit more than doubles PnL on unseen data; conditioning each RFQ's remaining move on the
move already seen (the bridge) adds ~15 % more.
