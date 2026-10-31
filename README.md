# Inter IIT IMC Quant Challenge 2026: dealer bots (team 3089)

The organisers' participant kit plus our tooling, one folder per round, and a dashboard.

| Read | For |
| --- | --- |
| **[CLAUDE.md](CLAUDE.md)** | current plan, the Round 2 facts, what Round 1 taught us, working rules |
| **[round3/README.md](round3/README.md)** | Round 3: products A-C, informed customers, commands |
| **[round2/README.md](round2/README.md)** | Round 2: rules, simulator, strategies, commands |
| **[round1/POSTMORTEM.md](round1/POSTMORTEM.md)** | how the field beat us in Round 1 |
| **[PARTICIPANTS.md](PARTICIPANTS.md)** | organisers' technical guide: sessions, bot interface, data formats, rules |
| `IMC_TRADING.pdf` | the problem statement |

## Setup

You need Python 3.11 or later (submissions run on 3.11).

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1                       # Windows PowerShell;  Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, set UTF-8 output before running the organisers' simulator (it prints check marks):
`$env:PYTHONUTF8=1` in PowerShell, `export PYTHONUTF8=1` in bash.

## Round 2 workflow

| Step | How |
| --- | --- |
| 1. Start a bot | copy [`round2/strategies/kalp_r2_v4.py`](round2/strategies/kalp_r2_v4.py) (current best) or the organisers' starter [`round2/kit/r2_participant.py`](round2/kit/r2_participant.py) to a new file in `round2/strategies/` |
| 2. Check it | `python demo/run_demo.py --bot round2/strategies/<file>.py --data round2/data/r2_data.csv --rules round2/data/r2_settlement_rules.csv --check-only` |
| 3. Measure it | `python round2/sim/run.py round2/strategies/<file>.py --field all --toxic all` (Round 2 rules; seconds, not minutes) |
| 4. Compare versions | `python round2/sim/run.py old.py new.py --field all` (paired on identical sessions) |
| 5. Write it up | `round2/explanations/<file>.md` from the template; log every experiment in `round2/experiments_log.md` |
| 6. Submit | rename to `<team>_round2.py`; pre-flight again |

The local `rfq/` engine is the organisers' updated one and implements the Round 2 interval limits. Use `round2/sim/`
for Round 2 numbers and `python r2/r2_demo.py --bot FILE` for the organisers' pre-flight check.

## Round 3

See [round3/README.md](round3/README.md). Simulator: `python round3/sim/run.py BOT --customers fit,clean --field mixed,aware` (PnL) and `python round3/sim/points.py BOT --pop all` (40-team points); tests: `python round3/sim/test_sim.py`. Organisers' check: `python r3/r3_demo.py --bot FILE --check-only`.

## Round 4

Plan and notes in [round4/README.md](round4/README.md). Kit in `r4/` (200 products, customer types given; check with `python r4/r4_demo.py --bot FILE --check-only`). Facts in [CLAUDE.md](CLAUDE.md). Points per the problem-statement (quadratic) rule: `python eval/points/official_points.py`.

## Dashboard

```bash
python web/server.py          # then open http://127.0.0.1:8000
```

- **Arena tab** (default): tick any number of bots (everything in `round2/candidates/`, `strategies/`, `opponents/`, `kit/`, or an uploaded .py), pick rival fields and customer situations, and run a tournament: *pit* (all bots in the same sessions) or *heats* (shuffled heats of ~8, for 20-60 bots). Live progress with Cancel; shows a sortable leaderboard (score = mean - 0.5 sd, mean, se, sd, p5, losing %, win %, mean rank, edge, inventory, penalties, toxic PnL ...), bar chart with error bars, risk-return scatter, rank by scenario, PnL distributions, head-to-head win-rate matrix, and per-tick PnL / inventory of recorded sessions. Saved runs reload from the list or from `#arena/<run id>`. The same tournament runs from the command line: `python round2/sim/arena.py --dir round2/candidates --mode heats`.
- **Backtest tab:** paired runs of a few bots through `round2/sim` with a rival-field scenario, a customer mix (toxic situations), synthetic or replayed prices. Shows the `run.py` summary columns, per-tick PnL, inventory against the end and interval limits, and price with fills for a recorded session.
- **Dataset tab:** prices, the gap between each formula product and its settlement formula (C - 2A, D - 2B, E - (C + D)), moves, volatility, correlations.
- Runs are kept in `web/runs/` (not tracked). The Round 1 tabs were removed; the Round 1 tools stay in `tools/`.

## Contents

| Path | What it is |
| --- | --- |
| `round4/` | Round 4 plan: same strategy as R3 (volume + orders, PnL positive), R3 recap, kit facts, task list |
| `round3/` | Round 3 notes and strategies (`strategies/r3_starter.py` is the organisers' starter) |
| `round2/` | Round 2 data, organisers' R2 kit files, our simulator, strategies, opponents, ideas, experiment log |
| `round1/` | Round 1 post-mortem, organisers' results, our final bots and submission, analysis scripts |
| `tools/` | Round 1 batch tools on the organisers' engine (`backtest.py`, `compare.py`, `arena.py`, `fast_test.py`); not used by the dashboard |
| `web/` | the dashboard |
| `r1/`, `r2/`, `r3/`, `r4/`, `kit/`, `examples/`, `rfq/` | organisers' kit (25 Oct update): per-round folders (`r2/r2_demo.py` is the R2 check), shared simulator, example dealer, engine and SDK (`rfq/sdk.py`: `round_quote`, `round_lot`); `r1/sessions/` has the published R1 results |
| `demo/` | the earlier kit folder, kept for the R1-era tools in `tools/` |
| `requirements.txt`, `environment.json` | pinned packages and the submission contract |
