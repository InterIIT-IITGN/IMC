# Backtesting protocol

How we test strategies so that numbers in this folder are comparable, and the traps that gave us
misleading numbers before. Read this before quoting a result.

## What a "session" is

`demo/run_demo.py` replays 12 intervals (default) of the demo price history against your bot (`dealer_1`) and
up to two example opponents, then settles. One session = one price window x one RFQ seed. For a given
(data file, start row, seed, opponent settings) the prices and RFQs are fixed, which is what makes paired
comparisons possible. Results are **nearly but not exactly reproducible**: sessions run in real time over
websockets, so message timing can vary slightly, more so when many sessions run at once. Re-running 8
identical sessions 11 at a time, 5 gave identical PnL and 3 differed by 0.1 to 0.5 (mean difference -0.07);
re-running 52 sessions in a quieter batch reproduced every one exactly. Treat paired differences below
about 0.2 as zero.

**Use `--jobs 5` for paired comparisons.** At the default (CPU count - 1 = 11 on a 12-core machine), two
runs of *identical* code differed in 38 of 52 sessions, by +/- 1.4 PnL, with `STALE_PRICE` rejects: as large
as the effects we were trying to measure. At `--jobs 5`, the same check matched in 52 of 52 sessions.

**Count price windows, not sessions, for the standard error.** Seeds sharing a start row share a price path,
and a change's effect is mostly set by the path (for example, the hedge deadband lost 6 to 11 PnL in all four
seeds of the row-960 window). Average the paired difference over seeds within each window, then take the
standard error over the windows (13 for `--rows 0-960:80`). `compare.py`'s per-session standard error is
about 2x too optimistic for such changes.

## Running tests

Batch runs from the command line ([`../tools/`](../tools/README.md)) are the main way to compare versions:
`tools/backtest.py` runs many sessions in parallel and `tools/compare.py` pairs them. The dashboard
(`python web/server.py`, open http://127.0.0.1:8000, Backtest tab) is for looking at individual runs.

Dashboard (`python web/server.py`, open http://127.0.0.1:8000, Backtest tab): choose the file, put several
seeds in the Seeds box (`1,2,3,4,5,6,7,8`), run. The "All seeds" table gives per-seed PnL and the mean. The
dashboard decomposes every run from the audit log and its PnL matches the exchange's result to 4 decimals.

Command line (Windows needs UTF-8 output: `$env:PYTHONUTF8=1` in PowerShell, `PYTHONUTF8=1` in bash):

```bash
python demo/run_demo.py --bot round1/strategies/kalp_v2_round1.py --data demo/demo_data_holdout.csv \
    --seed 3 --start-row 480 --interval 1 --rfqs 3 --opponent-edges 0.01,0.06
```

| Option | Meaning |
| --- | --- |
| `--data`, `--rules` | price history and settlement rules (demo files by default) |
| `--seed`, `--start-row` | RFQs and opponents; which stretch of the price history |
| `--intervals`, `--interval` | session length and seconds per interval (real timing is 5) |
| `--rfqs` | customer RFQs per interval (demo 3; "later rounds" more) |
| `--opponents` | 0 to 2 example dealers |
| `--opponent-edges LOW,HIGH` | the opponents' random markup range (demo 0.03,0.20) |
| `--opponent-bot FILE` | use any dealer file as the opponents, e.g. a mirror match |
| `--products JSON` | per-product limits and fees, e.g. `'{"A": {"max_long": 30, "max_short": 30}}'` |
| `--check-only` | pre-flight only |

## Standard test recipes

| Question | Setup |
| --- | --- |
| Quick sanity check | 8 seeds, `--interval 1`, default opponents, `demo_data` |
| Is a change better? | **Paired**: run old and new on identical (data, seed, start row, settings), compare per session. 100+ sessions. |
| Out of sample | tune on `demo_data.csv` only; confirm on `demo_data_holdout.csv` |
| Real timing | `--interval 5` (the closing window has 3 updates, not 19). Slow: about 1 minute per session. |
| Tighter competition | `--opponent-edges 0.02,0.10`, `0.01,0.06`, `0.005,0.02`; also `--opponent-bot` with the strategy itself |
| Heavier load / speed | `--rfqs 10` and `--rfqs 100` (check for SLOW, late messages, timing) |
| Different limits | `--products` with other limits (the arbitrage cap in v2 exists because of this) |
| No formula product | a rules file with every product `LAST_PRICE`, and `settlement_rules` set to match in the bot's parameters |

## Sample sizes and noise

- A 12-interval session at 3 RFQs has a PnL standard deviation of about **15 points**; more RFQs or intervals
  raise it. So 8 sessions give a mean good to about +/- 5. Always report the standard error
  (`sd / sqrt(n)`) next to a mean.
- **Paired** differences have a far smaller spread (about 1 to 2 points) than unpaired means, because
  the price path and RFQs cancel. Use them when comparing two versions. An unpaired 32-session test
  can't resolve a 3-point improvement.
- Most of a session's variance is the price move between a customer match and the hedge, which has
  zero mean (see experiments log #11). Don't read a single session as skill or a flaw.

## Traps we fell into

1. **Sessions sharing a price window are not independent.** Seeds 1-8 at start rows 0, 300, 600, 900 are
   only four distinct price windows. A strategy that held a long position looked like +70 vs +13 because the
   four windows happened to trend up; over 27 windows it was worse and wildly more variable. Use many start
   rows (we use 13 to 27, spaced 40 to 80 ticks apart) and count windows, not sessions.
2. **In-sample tuning on `demo_data.csv`.** Anything tuned there is flattered. Confirm on the holdout.
   The same two files are all we have, so tune sparingly.
3. **1 s versus 5 s intervals.** 1 s is much faster to run, but the closing window then holds about 19
   price updates instead of 3, and slow code is punished harder. Confirm important results at 5 s.
4. **The example opponents are weak.** They quote a random 0.03-0.20 markup, hedge immediately and ignore
   settlement rules. Always also test against tighter opponents.
5. **`--seed` does not fix the price path.** The same seed on a different data file or start row is a
   different session. Compare like with like.
6. **The "fees > markup" warning is misleading.** It compares fees with customer markup only, but most of the
   fees may pay for the arbitrage, which earns far more than it costs.
7. **`rank1` depends on two weak opponents.** A high share of first places against the demo dealers says
   little; PnL and orders won say more.
8. **Dashboard run folders** (`web/runs/`) with no `results.json` are unfinished or cancelled runs; ignore them.
9. **Slow code is a strategy bug.** An early version was too slow at 100 RFQs and lost about 640 per
   session, probably from quoting off stale prices (experiments log #5). Check timing with `--rfqs 100`.

## Reading a result

Decompose PnL before drawing conclusions. For a single session, from the audit log (the dashboard's Trades
and RFQs tables show the pieces):

| Piece | Where it comes from | Expectation |
| --- | --- | --- |
| Customer markup | quote price versus exchange price at the match, times quantity | positive, small per order |
| Match-to-hedge move | one price move between the match and the hedge | zero mean, large variance |
| Exchange fees | hedging and arbitrage trades | negative, small |
| Basket (spread) position | B versus 2A held to settlement | positive when the arbitrage works |

## Batch harness

`tools/backtest.py` and `tools/compare.py` (see [`../tools/README.md`](../tools/README.md)) run the grids
above and the paired comparisons used throughout this folder. Example, as used for the v1 versus v2 table:

```bash
python tools/backtest.py round1/strategies/kalp_round1.py    --opp-edges 0.01,0.06 --seeds 1-4 --rows 0-960:80 --dump out/v1.json
python tools/backtest.py round1/strategies/kalp_v2_round1.py --opp-edges 0.01,0.06 --seeds 1-4 --rows 0-960:80 --dump out/v2.json
python tools/compare.py out/v1.json out/v2.json
```

(The results in this folder were produced with an earlier scratch version of this harness; the
checked-in tools are a cleaned-up copy. Re-running one scenario (52 sessions) with them reproduced the
scratch harness's per-session PnL exactly.)
