# Round 8: start here

Kit `r8/` (Drive 2026-11-21, imported 2026-11-23), P = 2,500, products `M001`-`M300`, 400 intervals, same rules as Rounds 6-7.
**Scoring: the quadratic PS rule** (the organisers' R7 table uses it). Ignore the linear table in `PARTICIPANTS.md`.

| Read | For |
| --- | --- |
| `EDA.md` | the R8 kit vs R6 and R7, the roster, why R7 went worse than R6, what a port must change |
| `TESTING.md` | **how to test: the real-time backtester only** (rules, protocol, machine hygiene) |
| `REMOTE.md` | running everything on the Linux machine over SSH: tuning stages 2-3, pre-flight, real-time backtests |
| `backtest/README.md` | the backtester: the kit's exchange and runner, 23 bots, live job's machine, PS points |
| `../common-guidelines.txt` | organisers' advice for Rounds 7-9 |
| `../CLAUDE.md` | the whole competition's notes, rounds 1-7 |

## The numbers that matter

- **Customer horizon 6 intervals** (R6 5, R7 4).
  - Smart: EL5P 0.568, WL2X 0.567, HL4I 0.556.
  - Dumb: FI8G 0.441, MH8G 0.441, WC5L 0.454.
  - The other six ≈ 0.5.
- **Fee 2.5 bps** (was 2). **Impact half-life median 16.8 s** (R7 11.2). RFQ cap 320, mean 168 per interval.
- Formula breach penalties up to 123, max-risk penalties up to 615 per unit. Weight sums up to 98. Depth 7.
- **R7 lesson: PnL rank beats flow.** We were 5th (3,008) on PnL rank 8. The same flow with 75k PnL would have won the round.

## Where things go

| Path | What |
| --- | --- |
| `round8/strategies/<name>_r8_*.py` | bots: one file each, standard library + numpy + `rfq.sdk`, no file reads, constants embedded |
| `round8/fields/*.json` | 23-bot fields for the backtester (`backtest/field_template.json`) |
| `round8/results/` | result summaries worth keeping (raw backtest folders `round8/results/bt*/` are git-ignored) |
| `round8/experiments_log.md` | every idea tried, with its numbers |
| `round8/analysis/` | EDA scripts (`compare_r7_r8.py [r6 r7 r8]`, `horizon_r8.py`, `r6_vs_r7_results.py`, `r7_whatif.py`) |

## First R8 ports (2026-11-23; pre-flight passed on numpy 2.3.5, not yet compared)

Each is its R7 parent with the R8 tables (rules, volatilities, roster) and horizon 6; nothing else changed.
- R7 family (`round7/sayeed/embed.py --kit r8 --horizon 6 --bot FILE`): `bhavay_r8.py` (R7 submitted bot), `harsh_r8.py`,
  `akshit_r8.py`, `sayeed_r8.py`.
- R6 lineage (`python round8/strategies/build_kalp.py`):
  - `kalp_r8_r6set.py` = the R6 final's settings (live R6 PnL 106k, 3rd);
  - `kalp_r8_r7set.py` = the R7 Kalp final's flow budget.

**Testing: the real-time backtester only (`round8/TESTING.md`).** The fast simulator (`round6/sim/`) was deleted on 2026-11-26.

## Workflow

1. Port or write a bot in `round8/strategies/`.
2. Pre-flight it on the live numpy: `python r8/r8_demo.py --bot FILE --check-only`, and the 0 / max RFQ modes.
3. Smoke test in the backtester (`--intervals 12`, ~70 s).
4. Compare candidates in the same field and the same seeds: `backtest.py run --field round8/fields/X.json --sessions N`.
   Read the bootstrap band and P(1st), not only the mean.
5. Log every result in `experiments_log.md`.

Real-time sessions take ~35 min each (100 sessions ~12 h at 5 at a time): plan fewer, better-chosen variants instead of sweeps. Confirm the
finalists in the backtester, which is the only place latency, contention and halts show up.
