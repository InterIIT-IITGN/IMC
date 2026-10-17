# Inter IIT IMC Quant Challenge 2026: participant kit

Everything you need to build and test a dealer bot locally.

| Read | For |
| --- | --- |
| **[Inter IIT IMC Quant Challenge.md](Inter%20IIT%20IMC%20Quant%20Challenge.md)** | the challenge, round dates, round format, submission format, scoring |
| **[PARTICIPANTS.md](PARTICIPANTS.md)** | the technical guide: how sessions run, your bot's interface, data formats, rules |

## Quick start

You need Python 3.11 or later. Submissions run on Python 3.11.

```bash
python3 -m venv .venv
source .venv/bin/activate                       # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

cp demo/demo_participant.py myteam_round1.py    # start from the baseline bot
python demo/run_demo.py --bot myteam_round1.py  # check it, then run a full demo session
```

**Useful variations:**

```bash
python demo/run_demo.py --bot myteam_round1.py --check-only             # pre-flight check only, a few seconds
python demo/run_demo.py --bot myteam_round1.py --data demo/demo_data_holdout.csv  # test on data you didn't tune on
python demo/run_demo.py --bot myteam_round1.py --seed 7 --start-row 600 # other RFQs and another stretch of prices
python demo/run_demo.py --bot myteam_round1.py --rfqs 100               # the RFQ load of later rounds
python demo/run_demo.py --help                                          # every option
```

The demo replays the same data every run, so a result on rows you tuned on is in-sample. See PARTICIPANTS.md §2 and §11 for testing your bot honestly.

## Dashboard (data explorer + backtester)

```bash
python web/server.py          # then open http://127.0.0.1:8000
```

- **Dataset tab:** prices by tick, settlement-formula spread, tick moves, rolling volatility, distribution, correlations. Drag on a chart to zoom (all charts follow), shift+drag to pan.
- **Backtest tab:** pick a file from `strategies/` or upload a `.py` dealer, set parameters and seeds, and run. It shows PnL by tick for every dealer, price with your fills, inventory against limits, fees and penalties, markup per fill, and the trade and RFQ tables. Several seeds give a per-seed table with the mean.
- It runs `demo/run_demo.py` underneath, so results match the command line. Runs are kept in `web/runs/`.

## Contents

| Path | What it is |
| --- | --- |
| `demo/demo_participant.py` | baseline bot and template; fill in the marked sections |
| `demo/run_demo.py` | development simulator: pre-flight checks your bot, then runs a session against example opponents |
| `demo/demo_exchange.py` | demo exchange: replays `demo_data.csv`, settles with `demo_settlement_rules.csv` |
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
