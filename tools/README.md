# tools

Batch testing for dealer strategies. Both scripts use only the standard library and run from the repo root.

| Script | What it does |
| --- | --- |
| [`backtest.py`](backtest.py) | Runs a grid of demo sessions (seeds x start rows) in parallel and prints mean PnL with its standard error, orders won, fees, penalties and first-place share. `--dump FILE` saves one record per session. |
| [`compare.py`](compare.py) | Compares two or more dump files **session by session** (a paired comparison) or summarises one. |

Each session is a normal `demo/run_demo.py` run, so numbers match the command line and the dashboard.
`backtest.py` removes its temporary output folders when it is done.

## Quick use

```bash
# 1. How good is a bot? 8 seeds x 13 price windows = 104 sessions, on the holdout data
python tools/backtest.py strategies/round1/kalp_v2_round1.py --data demo/demo_data_holdout.csv \
    --seeds 1-8 --rows 0-960:80 --dump out/v2.json

# 2. Is a change better? run both versions identically, then compare
python tools/backtest.py strategies/round1/kalp_round1.py    --seeds 1-4 --rows 0-960:80 --dump out/v1.json
python tools/backtest.py strategies/round1/kalp_v2_round1.py --seeds 1-4 --rows 0-960:80 --dump out/v2.json
python tools/compare.py out/v1.json out/v2.json
```

The `out/` folder is yours to create; it is not tracked. Both scripts print a full option list with `--help`.

## backtest.py options

| Option | Default | Meaning |
| --- | --- | --- |
| `bot` | | dealer file (positional) |
| `--params` | `{}` | JSON for `Dealer(**params)` |
| `--data`, `--rules` | demo files | price history and settlement rules |
| `--seeds` | `1-8` | `1-8` (inclusive range) or `1,2,5` |
| `--rows` | `0,300,600,900` | start rows; `0-960:80` means 0, 80, ..., 960. **Count price windows, not sessions** (see below) |
| `--interval` | 1 | seconds per interval. 1 is fast; 5 is real timing (about 1 minute per session) |
| `--intervals` | 12 | intervals per session |
| `--rfqs` | 3 | customer RFQs per interval |
| `--opponents` | 2 | example dealers (0 to 2) |
| `--opp-edges` | `0.03,0.20` | opponents' random markup range; lower both for tighter competition |
| `--opp-bot` | none | use a dealer file as the opponents (e.g. a mirror match) |
| `--products` | none | per-product settings JSON, e.g. `'{"A": {"max_long": 30, "max_short": 30}}'` |
| `--jobs` | CPU count - 1 | sessions run at once |
| `--dump` | none | save per-session results for `compare.py` |

## compare.py

```bash
python tools/compare.py old.json new.json                    # paired difference: PnL, orders, fees, penalties
python tools/compare.py old.json new_a.json new_b.json       # one baseline, several variants
python tools/compare.py old_demo.json,old_holdout.json new_demo.json,new_holdout.json   # combine data files
python tools/compare.py old.json                             # summary of a single run
```

Sessions are matched on (data file, seed, start row). Differences are shown as mean +/- one standard
error, with how many sessions were better, worse and unchanged.

## Reading the numbers

- **Use paired comparisons to decide between versions.** A session's PnL varies by about 15 points, but
  the difference between two versions on the *same* session varies by 1 to 2, so a 3-point improvement
  is visible.
- **Sessions that share a start row share a price path.** 8 seeds at 4 start rows is 4 independent price
  windows, not 32 sessions. Use 13 or more start rows. (This once made a bad idea look like a +57 gain.)
- **Running the same sessions twice does not give bit-identical results**: sessions run in real time over
  websockets, so message timing can differ slightly, more so with many sessions running at once. Re-running
  8 identical sessions 11 at a time, 5 matched exactly and 3 differed by 0.1 to 0.5 PnL (mean difference
  -0.07); a quieter 52-session re-run matched every session. Ignore paired differences below about 0.2.
- **Pass `--jobs 5` when comparing versions.** At the default 11 jobs, identical code differed by
  +/- 1.4 PnL across 52 sessions; at 5 jobs it matched exactly. A run takes about 3 minutes per 52 sessions.
- **The standard error should be over price windows, not sessions** when a change's effect depends on the
  price path: average each window's seeds first (see the backtesting protocol).
- **Tune on `demo_data.csv`, confirm on `demo_data_holdout.csv`.**
- More guidance and the traps we hit: [`../strategy_explanations/backtesting_protocol.md`](../strategy_explanations/backtesting_protocol.md).
