# Round 3 submission: `round3/final_submission/3089_round3.py`

**Update 2026-10-28: the submission is now `kalp_r3_v2`** (v1 below + an adaptive volume controller). Instead of a fixed
edge of -0.05, quote aggressiveness moves within the session so that our filled orders and notional stay just ahead of the
best single rival's (winners are named in every customer result): per-unit edge 0.01 -> -0.06 (x vol scale) plus a per-order
bonus 0 -> -0.3 / size; behind (ratio < 1.05) -> more aggressive, ahead by > 15% -> less. Rivals giving away more than 150 per
session (pro rata) are treated as ineligible and ignored. Why: against eligible volume teams that also run trend books
(`volwar_hard`), the fixed -0.05 fell to 1807 points; paying more everywhere loses PnL rank (worth twice volume or orders)
and halves PnL in soft fields. v2: mean 1896, worst 1877 over 8 populations (fixed -0.05: 1886 / 1807), PnL 242-380 per
session. Details and all numbers: `round3/experiments_log.md`, section "2026-10-28: the volume strategy". The rest of this
document (trend book, informed flow, hedging) still applies; the quoting section and points tables describe v1.


Built from `round3/strategies/kalp_r3_v1.py` (the research version, with switches for every variant tested).
Experiments, with numbers: `round3/experiments_log.md`. Pre-flight: `python r3/r3_demo.py --bot round3/final_submission/3089_round3.py --check-only`.

## The strategy in four parts

1. **Trend book (where the PnL comes from).** A and B trend: the variance ratio is about 3 over a session, and an EWMA of past
   log moves (half-life 20 ticks) predicts the next moves with t of about +6 on the real history. The bot holds a near-full
   position in the trend direction in each factor, X_A = A + C and X_B = B + C: up to ±100 during the session (the interval
   limit) and ±75 at settlement (A or B 50, plus C 25 when the two trends agree). On the history this alone earns about +400
   per session, roughly 40x what quoting earns.
2. **Informed flow (a small tilt).** The net signed RFQ count of FK5S, H3VN and MR8Y per factor (a C RFQ counts for both
   factors) adds to the forecast. It adds information on top of momentum on the history (t +2), and the history shows
   the informed RFQs *lead* the price and do not follow it. The weight is small (0.01 per RFQ at 20 RFQs per interval,
   scaled by sqrt(20/n) for n RFQs per interval) so that wrong ids cost little. Every RFQ is visible whether we win it or not.
3. **Quotes (volume and orders, half the points).** Every customer, informed or not, gets fair ± edge with edge = −0.05 ×
   the product's volatility scale (A 1, B 0.62, C 1.18), i.e. slightly *through* fair, to win most RFQs. Fair is the
   settlement formula (C = A + B, not C's exchange price) plus one tick of expected drift (0.3 × EWMA move). C quotes are skewed
   by the C inventory (0.002 per unit).
4. **Hedging.** After every fill the A/B book is traded back to *target − C*, so a customer fill (informed or not) carries
   one tick of risk plus a fee. C is traded on the exchange only to stay inside its cap (40 during, 25 at the end), to line up
   with the factor targets in the closing window, or when the C − (A + B) gap is beyond ±0.12 (C settles at A + B, so the gap
   is locked in).

## Parameters and why

| parameter | value | why (tuned on synth seeds 1000+, confirmed on seeds 5000+/7000+ and replay) |
| --- | --- | --- |
| `mom_hl` | 20 ticks | flat optimum 20-25 (394 vs 385 at 15, 384 at 40) |
| `mom_sat` | 0.05 | a near-full book is best: 394 (0.05) vs 355 (0.15) vs 279 (0.3) |
| `book`, `book_end` | 100, 75 | the interval limit; the end limits A/B 50 + C 25 |
| `flow_w` | 0.01 | history fit is 0.016; 0.01 keeps most of the gain (+14 to +55) and costs only 7-15 when the ids are wrong |
| `edge` | −0.05 | maximises points in every population (table below); costs ~95 PnL per session |
| `drift_beta` | 0.3 | 0.25-0.5 best (+14 vs 0) |
| `informed_edge` | 0 | hedged informed flow costs 1.5-4 per session for +33% orders; quoting them wide loses points |
| `c_skew`, `c_cap` | 0.002, 40 | no skew −17 to −23; 0.004+ gives away edge |
| `arb_thr`, `arb_size` | 0.12, 20 | the arb adds nothing measurable (±5); kept for locked-in value at extreme gaps |

## Results

**Points** (`round3/sim/points.py`, 40 teams, 3 rounds x 50 sessions, report seeds 7000+; max 2000; min over rounds in brackets):

| population | customers fit | impact | other (wrong ids) |
| --- | --- | --- | --- |
| naive | 1901 (1901) | 1901 (1901) | 1901 (1901) |
| competitive | 1901 (1901) | 1901 (1901) | 1901 (1901) |
| aware | 1901 (1901) | 1901 (1901) | 1901 (1901) |
| sleepy | 1901 (1901) | 1901 (1901) | 1901 (1901) |
| hogwar | 1901 (1901) | 1901 (1901) | 1901 (1901) |
| trend (13 rivals run a momentum book) | 1885 (1877) | 1901 (1901) | 1885 (1853) |

Eligible in 100% of rounds. 1901 = rank 1 in PnL, volume and orders. The sd across rounds is 0 to 23. The same bot at edge +0.01
scores as low as 1326 (trend) and 1601 (hogwar).

**PnL per session** (solo vs field `mixed`, report seeds): +278 (clean), +289 (impact), +348 (fit) at edge −0.05; sd ~450,
23-28% losing sessions. **Replay of the real history** (100 windows, real RFQs, 20 per interval): +386 (field mixed),
+380 (tight). Over 500 live sessions the standard error of the average is about 20, so eligibility holds unless the true
mean is near zero.

**Live demo** (organisers' websocket exchange, one session): +248, 194 orders, 0 rejects, 0 penalties.

## Measured vs assumed

Measured on the real history:
- The trend (momentum t +5 to +7, both halves positive; the synthetic price model reproduces its PnL at every half-life)
- The informed ids' flow leads the drift (pooled t +3.4 at 100 ticks; +1 to +2.2 when the ids are chosen on the other half)
- The informed flow does not follow past moves (t ≈ 0), which points to price impact
- The C gap: sd 0.099, autocorrelation 0.93

Assumed:
- **Live prices come from the same model as the history.** The organisers say so ("a different random path from the same model").
- The informed mechanism: look-ahead (accuracy 0.54-0.70) or impact (fitted 0.022). The bot does well under both.
- **The rival field is my calibration.** No population has a rival as aggressive as us on both the trend book and quotes.
- **Customer hidden limits are the demo's (0.05-0.25).** Quoting through fair is always inside them.
- 50 RFQs per interval live and 10 intervals per session. The flow weight adapts to the RFQ count, and nothing else depends on it.

## What would make it fail

1. **No trend in the live prices.** With `drift_mult` 0 and nobody informed, momentum earns about 0, and edge −0.05 loses about
   90 per session, so the bot would be ineligible (zero points). This is the main risk. The history rejects that world at
   t of about 5, and with half the drift the bot is still well positive. A safer setting is `edge=-0.03`: it loses only one
   rank in the trend population (1776 vs 1901) and keeps about 40 more PnL per session.
2. **A rival with an equally strong trend book.** Our quoting costs about 95 per session, so such a rival would beat us on PnL
   (rank 2 = −50 points). We would still lead on volume and orders.
3. **A different limit set live.** The bot reads `market["products"]` for the limits; the defaults are the kit's.
4. **A slow machine.** The runner drops stale price updates. The EWMA handles gaps, and every call is a few milliseconds.

## Ideas that failed or were dropped

- **Online detection of informed customers.** Worth 0 ± 10 per session. Ten intervals are too few, and the Dealer is rebuilt every session.
- **Clearing-price learner** (undercut the observed winning prices). It only sees the prices of RFQs it lost, so it never quotes wider.
- **Avoiding or widening the informed ids.** Once fills are hedged, their flow is cheap volume. Unhedged, it costs up to 155 per session at accuracy 0.70.
- **Holding customer inventory unhedged.** It earns some of the trend through the skew (+300), but the explicit book does better with lower variance.
- **Gap arb as a profit source.** Not measurable on top of C quoted off A + B.
