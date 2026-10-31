# Round 3 (products A-C, informed customers)

Organisers' kit: [`r3/`](../r3/) (added 2026-10-27). Round 3 is worth P = 1,000 (scoring rules in CLAUDE.md).

## Facts

From the organisers (2026-10-27): **10 intervals per session, 500 sessions, 50 RFQs per interval**. The same customer ids
are used for testing, and **each id has the same type (informed / random / uninformed) in every session**.

From the kit (`r3/r3_exchange.py`, `r3/r3_participant.py`, `r3/r3_settlement_rules.csv`):

- Products **A, B, C**. A and B settle at their last price (independent); **C settles at A + B**. On the exchange C trades
  near A + B with a gap that reverts to zero.
- RFQs come from a fixed roster of **12 customer ids** (`r3/r3_rfqs.csv`: 300 intervals of history, 20 per interval, in step with
  `r3_data.csv`). Sizes 2/4/10, products uniform A/B/C, ~8% of the flow per customer.
- Limits: end of session A 50, B 50, C 25; during session (every interval boundary) 2x. Penalty per unit beyond a limit:
  A 1.0, B 0.5, C 1.5. Fee per unit: A 0.01, B 0.01, C 0.02. Customer fills may exceed limits; exchange trades past the
  interval limit are rejected. Demo hidden customer limit offset: (0.05, 0.25).
- Check the limits against the live `market["products"]`; the sim reads the demo's numbers.

## What the history says (scripts in [`analysis/`](analysis/))

- **Informed customers:** FK5S, H3VN and MR8Y are the only ids whose RFQs lead later moves (signed-move t-stats of +2 to +3.4 at
  horizons of 20-200 ticks, positive in both halves of the history; hit rate about 54%). The rest are noise (|t| < 1.5 in the
  half-split; CN1W is consistently slightly negative). There is no short-horizon edge (t < 1 at 2-5 ticks), so this is information
  about the session's drift, not about the next tick. Treat the three ids as a hypothesis, not a fact: with 12 ids a max |t| of
  2.5 occurs by chance, and picking the top three after the fact inflates their t. The split-half stability is the better evidence.
- **Prices have persistent drift, not a random walk.** The variance ratio of A and B rises to about 3 at 100 ticks (one session) and 4 at
  200. A moves about 6.7 over a session (sd), twice a random walk. Inventory risk is therefore much larger than in R1/R2, and
  informed flow is worth more.
- **C - (A + B) gap:** sd 0.099, per-tick autocorrelation 0.93 (half-life about 10 ticks = one interval), mean about 0.
  Because C settles exactly at A + B, a gap arb (sell C, buy A and B when the gap is high) is locked in by holding to settlement.
- Intervals have 10 ticks (0.5 s); the matching price is the row 9 ticks into the interval.

## Simulator ([`sim/`](sim/))

| File | What |
| --- | --- |
| `r3sim.py` | engine wrapper (two-tier limits via `round2/sim/r2sim.R2Engine`), prices, customers, rivals, `run_session()` |
| `run.py` | batch CLI: bots x customer situations x rival fields, paired on identical sessions |
| `points.py` | 40-team points evaluator with 5 rival populations (39 individual rival bots each, most also run the gap arb) |
| `fit_prices.py` | refits the price model constants from `r3_data.csv` |
| `test_sim.py` | 10 tests: price stats, informed hit rate, paired RFQs, zero-quote bot, settlement, limits, replay, adverse selection, arb, impact mode |

**Prices** (`source=synth`, default): A, B log-returns = OU drift (3% of variance, persistence 0.99 per tick) + noise, fitted to the
variance-ratio curve of the data; C = A + B + AR(1) gap. `source=replay`: a window of the real `r3_data.csv` with the real RFQs of
that window (20 per interval, so it is the honest in-sample-ish check, not a 50-RFQ session).

**Customers** (`RosterCustomers`): the 12 real ids with their real shares. An informed id's side follows the fair-value move from the
interval's match to 100 ticks later (capped at settlement), right with probability `accuracy`; everyone else flips a coin. Named
situations (`--customers`): `fit` (the 3 fitted ids, accuracy 0.58), `clean` (nobody informed), `weak` (0.54), `strong` (0.70),
`many` (6 informed, 0.62), `short` (information only 30 ticks ahead), `other` (the informed ids are three *different* customers,
tests a bot that hard-codes the wrong ones). **Impact mode** (`impact`, `impact_hi`, `impact_other`, `impact_many`): informed
customers flip a coin and the price then moves their way (each informed RFQ pushes the drift; fitted to the history by
`analysis/calib_flow.py`). It matches the history's "flow leads but does not follow the price" pattern better than look-ahead. The accuracy is an assumption: the history only bounds it from below (~54% hit rate
after selection), and "random" vs "uninformed" are both modelled as coin flips because the data does not separate them.

**Rivals**: `FieldDealer` (one crowd, best price per RFQ; fields `none tight medium wide smart mixed aware`; `aware` quotes the
informed ids wide) for fast PnL runs, and `RivalDealer` individual bots for `points.py` (population `trend`: a third of the rivals also run a
momentum book). `run.py` runs every bot alone in its own copy of each session (same seeds); `--shared` puts them together. The informed flow adverse-selects whoever
wins it, so in `points.py` the rivals really take it on.

```bash
python round3/sim/test_sim.py                                                   # tests, ~15 s
python round3/sim/run.py BOT --customers fit,clean,strong --field mixed,aware --sessions 100
python round3/sim/run.py BOT_A BOT_B --customers all --field mixed              # paired comparison
python round3/sim/run.py BOT --source replay --sessions 100                     # real history windows
python round3/sim/points.py BOT --pop naive,competitive,aware --rounds 3 --sessions 100
python round3/analysis/customers.py                                             # who is informed
```
`run.py` columns: `edge` = fill price vs formula fair at fill time, `inform` = PnL of fills from the informed ids held to
settlement (the adverse-selection cost), `inv` = inventory PnL, `exch` = exchange-trade PnL net of fees. Set `PYTHONUTF8=1` on Windows.
Organisers' check: `python r3/r3_demo.py --bot FILE --check-only`.

## First results (starter bot variants, 2026-10-27)

- A fair-value quoter at 2 cents of edge that wins every RFQ loses about 547 per session on the informed customers' fills (accuracy
  0.70) and earns +4 on the rest. At the fitted accuracy 0.58 the same effect is smaller but still dominates the edge.
- Against a field that quotes the informed ids wide (`aware`), the informed flow lands on the tightest quoter: informed-fill PnL of a
  3-cent fair quoter goes from -63 to -192 per session. If rivals find the informed ids, a bot that does not will inherit them.
- Gap arb alone is worth about +6 per session (threshold 0.08, 20 units); flow decides the ranking, the arb provides eligibility.
- In `points.py` the unmodified starter earns 0 points (negative average PnL = ineligible).

## Result: the submission is `final_submission/3089_round3.py` = `strategies/harsh_r3_v1.py` (decided 2026-10-29)

**Harsh's bot** (branch `r3_harsh`) is the Round 3 submission. It holds the trend book on A and B with C as extra directional
exposure (full native A/B/C capacity: up to 150 per factor when the trends agree), tilts the forecast with the informed ids'
flow, hedges every customer fill to the book, and prices RFQs with an adaptive controller that buys orders and notional through
a per-order and a per-notional subsidy, funded by the session's formula-marked PnL, with a clearing-price learner so it does not
overpay. Independent 500-session rounds against 22 rivals (first place = full weight): 1914.9 points against strong volume-chasing
peers (1st of 23), 1382.8 in the two C-capacity arms-race fields (3rd of 23). Full write-up, parameters, stress tests and
reproduction: [`explanations/harsh_r3_v1.md`](explanations/harsh_r3_v1.md). Main risk (same as every bot here): no trend live
means negative average PnL and zero points; it loses about 196 per session at zero drift in Harsh's stress run.

How we got here (all in `experiments_log.md`): Kalp's v2 (trend book + adaptive volume controller, the earlier submission,
`strategies/kalp_r3_v2.py`), Sayeed's `sayeed_r3_mm`, the merged bot, and the "ace" family (C held as extra trend exposure during the
session, tuned trend parameters; `strategies/ace_r3*.py`, copies in `final_submission/candidates/`) were compared with Harsh's bot in
his stricter evaluator (`analysis/harsh_r3_research.py`): Harsh and `ace_r3_final` tie on mean points (1368 vs 1334 and 1341 vs 1341
over nine scenarios on two rival-field seeds), both well ahead of Kalp v2 (1059-1078) and Sayeed (750-842). Harsh wins against
volume-chasing peers, ace wins against the arms race and loses less at zero drift; the team picked Harsh's bot.
Every table behind these numbers: [`RUN_TABLES.md`](RUN_TABLES.md). `strategies/hybrid_r3.py` (ace core with Harsh-style
quoting) was a last experiment, tested on one set of seeds only and not validated.

## Layout

| Path | What |
| --- | --- |
| `sim/` | the simulator |
| `analysis/` | customer markouts, horizon scan, price statistics |
| `strategies/r3_starter.py` | copy of the organisers' starter, to build from |
| `strategies/kalp_r3_v1.py` | research bot: trend book + flow tilt + hedged quoting, with switches for every variant tested |
| `strategies/harsh_r3_v1.py` | **the submission:** three-product capacity, adaptive order/notional pricing, clearing-price learning |
| `final_submission/3089_round3.py` | **the submission**, identical to `strategies/harsh_r3_v1.py` (earlier Kalp v2 submission: `strategies/kalp_r3_v2.py`) |
| `final_submission/candidates/` | merged / ace / ace-final bots as candidates (not submitted) |
| `strategies/merged_r3.py`, `ace_r3*.py`, `hybrid_r3.py` | Bhavay's merged and ace research bots |
| `strategies/r3_candidate_3089_bot.py` | an extra team candidate (20-tick EWMA, size-aware quotes, factor hedging); untested against the official simulator, not submitted |
| `RUN_TABLES.md` | every column of the saved points runs and Harsh-evaluator runs |
| `explanations/strategy.md` | strategy, parameters, results, assumptions, failure modes |
| `analysis/signal.py`, `momentum.py`, `calib_flow.py` | informed flow as a signal, trend following, sim calibration |
| `../r3/` | organisers' files (do not edit) |
