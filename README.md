# Inter IIT IMC Quant Challenge 2026: dealer bots

The participant kit (simulator, demo data, templates) plus our own tooling: a dashboard for exploring data and
backtesting, batch test tools, the strategies we have written, and an explanation file for each strategy.

| Read | For |
| --- | --- |
| **[Inter IIT IMC Quant Challenge.md](Inter%20IIT%20IMC%20Quant%20Challenge.md)** | the challenge, round dates, round format, submission format, scoring (not in the repository yet; get it from the organisers) |
| **[PARTICIPANTS.md](PARTICIPANTS.md)** | the technical guide: how sessions run, your bot's interface, data formats, rules |
| **[strategy_explanations/](strategy_explanations/README.md)** | what each of our strategies does, what changed between versions, test results, and what we have already tried |

## Setup

You need Python 3.11 or later (submissions run on 3.11; newer syntax is flagged by the pre-flight check).

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1                       # Windows PowerShell;  Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, set UTF-8 output before running the simulator (it prints check marks), or it will crash on them:
`$env:PYTHONUTF8=1` in PowerShell, `export PYTHONUTF8=1` in bash.

## The workflow

| Step | How |
| --- | --- |
| 1. Start a bot | copy [`strategies/round1/my_strategy.py`](strategies/round1/my_strategy.py) (the organisers' baseline) or the current best, [`strategies/round1/kalp_v3_round1.py`](strategies/round1/kalp_v3_round1.py), to a new file in `strategies/` |
| 2. Check it | `python demo/run_demo.py --bot strategies/<file>.py --check-only` (a few seconds) |
| 3. Run one session and look at it | `python demo/run_demo.py --bot strategies/<file>.py`, or use the dashboard (below) |
| 4. Measure it properly | many sessions with [`tools/backtest.py`](tools/README.md); compare versions with `tools/compare.py` |
| 5. Write it up | add `strategy_explanations/<file>.md` from the template and a row in its index; log failed ideas in `experiments_log.md` |
| 6. Submit | follow the checklist in the strategy's explanation; the file must be named `<team>_<round>.py` |

A single session is very noisy (PnL standard deviation about 15 for a 12-interval demo session), so step 4
matters. Read [`strategy_explanations/backtesting_protocol.md`](strategy_explanations/round1/backtesting_protocol.md) before
quoting a result.

## Running a single session

```bash
python demo/run_demo.py --bot strategies/round1/kalp_v2_round1.py
```

The pre-flight check runs first, then a session against two example dealers, then a summary of your bot.

| Option | Meaning |
| --- | --- |
| `--check-only` | pre-flight check only |
| `--data demo/demo_data_holdout.csv` | test on data you didn't tune on |
| `--seed 7 --start-row 600` | other RFQs and another stretch of prices |
| `--interval 1` / `--intervals 30` | seconds per interval (5 is real timing) / session length |
| `--rfqs 10` | customer RFQs per interval (the demo has 3; later rounds have more) |
| `--opponent-edges 0.01,0.06` | the example opponents' markup range (demo 0.03,0.20); lower = tighter competition |
| `--opponent-bot FILE` | use a dealer file as the opponents instead (e.g. play against your own strategy) |
| `--products '{"A": {"max_long": 30}}'` | different position limits or fees |
| `--params '{"win_bonus": 0.04}'` | arguments for your `Dealer(**params)` |
| `--help` | every option |

The demo replays the same data every run, so a result on rows you tuned on is in-sample. See
PARTICIPANTS.md §2 and §11 for testing honestly.

## Dashboard (data explorer + backtester)

```bash
python web/server.py          # then open http://127.0.0.1:8000
```

- **Dataset tab:** prices by tick, the gap between a formula product and its settlement formula (e.g. B - 2A), tick moves, rolling volatility, move distribution, statistics, correlations. Drag on a chart to zoom (all charts follow); shift+drag to pan. Any CSV in `demo/`, `data/` or an upload can be shown.
- **Backtest tab:** pick a file from `strategies/` or upload a `.py` dealer, set parameters, seeds, intervals, RFQs and the opponents' markup range (or choose a dealer file as the opponents), and run. It shows PnL by tick for every dealer, price with your fills, inventory against limits, fees and penalties, markup per fill, and the trade and RFQ tables. Several seeds give a per-seed table with the mean. Past runs are listed and reloadable.
- It runs `demo/run_demo.py` underneath, so results match the command line. Runs are kept in `web/runs/` (not tracked).
- Restart the server after changing the code under `web/`.

## Batch testing

For results you intend to trust, use [`tools/`](tools/README.md):

```bash
# 104 sessions on the holdout data: 8 seeds x 13 price windows
python tools/backtest.py strategies/round1/kalp_v2_round1.py --data demo/demo_data_holdout.csv \
    --seeds 1-8 --rows 0-960:80 --dump out/v2.json

# is v2 better than v1? same sessions for both, then a paired comparison
python tools/backtest.py strategies/round1/kalp_round1.py --seeds 1-4 --rows 0-960:80 --dump out/v1.json
python tools/backtest.py strategies/round1/kalp_v2_round1.py --seeds 1-4 --rows 0-960:80 --dump out/v2.json
python tools/compare.py out/v1.json out/v2.json
```

`backtest.py` runs sessions in parallel and prints mean PnL with its standard error, orders won, fees and
penalties; `compare.py` shows the difference between two versions on identical sessions.

## Our strategies

| Strategy | Explanation | Status |
| --- | --- | --- |
| [`my_strategy.py`](strategies/round1/my_strategy.py) | [explanation](strategy_explanations/round1/my_strategy.md) | the organisers' baseline, for reference |
| [`kalp_round1.py`](strategies/round1/kalp_round1.py) | [explanation](strategy_explanations/round1/kalp_round1.md) | settlement-aware market maker; superseded by v2 |
| [`kalp_v2_round1.py`](strategies/round1/kalp_v2_round1.py) | [explanation](strategy_explanations/round1/kalp_v2_round1.md) | superseded by v3 |
| [`kalp_v3_round1.py`](strategies/round1/kalp_v3_round1.py) | [explanation](strategy_explanations/round1/kalp_v3_round1.md) | superseded by v4 |
| [`kalp_v4_round1.py`](strategies/round1/kalp_v4_round1.py) | - | Kalp final: hedge credit, breach guard, directional limits |
| [`raj_v4_round1.py`](strategies/round1/raj_v4_round1.py) | [explanation](strategy_explanations/round1/raj_v4_round1.md) | Raj + Kalp unified; strongest in arena runs |

Before a round, paste that round's `settlement_rules.csv` into the strategy's `SETTLEMENT_RULES` constant
(bots cannot read files at run time) and check the round's limits and fees against what we tested.

## Contents

| Path | What it is |
| --- | --- |
| `strategies/round1/` | our Round 1 dealer bots (one folder per round) |
| `strategy_explanations/` | one markdown file per strategy, plus the testing protocol and the experiments log |
| `tools/` | `backtest.py` (parallel sessions) and `compare.py` (paired comparison) |
| `web/` | the dashboard: `server.py`, `analyze.py` (turns a session's audit log into per-tick series), `static/` |
| `demo/run_demo.py` | development simulator: pre-flight checks your bot, then runs a session against example opponents |
| `demo/demo_participant.py` | the organisers' baseline bot and template; fill in the marked sections |
| `demo/demo_exchange.py` | demo exchange: replays a price history, settles with a rules file |
| `demo/demo_data.csv`, `demo/demo_settlement_rules.csv` | sample data, in the same format as each round's data release |
| `demo/demo_data_holdout.csv` | a second history from the same model with a different path: test on it, don't tune on it |
| `examples/dealer.py` | baseline opponent used by the simulator |
| `rfq/sdk.py` | helpers you may import: `round_quote`, `round_lot` |
| `rfq/` (everything else) | runner and local exchange used by the simulator; your bot doesn't import these |
| `requirements.txt`, `environment.json` | the pinned packages and the submission contract (limits, allowed imports) |

**Messages you may see:**

| Message | Meaning |
| --- | --- |
| `✗` during pre-flight | your file breaks a rule or would be rejected; the line says what to fix |
| `SLOW:` | a call took more than half its time limit |
| `BOT STOPPED:` | your bot raised, exited, or took longer than 1 s; its traceback follows |
| `SESSION PROBLEM:` | a connection or login problem, e.g. a wrong port or token, or the session already ended |

Need a Python module that isn't in the environment? Ask the organisers (see the challenge document).
