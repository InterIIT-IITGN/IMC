# Inter IIT IMC Quant Challenge 2026: dealer bots (team 3089)

The organisers' participant kit plus our tooling, one folder per round, and a dashboard.

| Read | For |
| --- | --- |
| **[CLAUDE.md](CLAUDE.md)** | current plan, the Round 2 facts, what Round 1 taught us, working rules |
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

Our local `rfq/` engine is the organisers' Round 1 engine: it has no interval limits. Use `round2/sim/`
for Round 2 numbers; `demo/run_demo.py` is still the right pre-flight check.

## Dashboard

```bash
python web/server.py          # then open http://127.0.0.1:8000
```

- **Round 2 tab** (default): runs bots through `round2/sim` with a rival-field scenario, a customer
  mix (toxic situations), synthetic or replayed prices, separate (paired) or arena mode. Shows the
  `run.py` summary columns, per-tick PnL, inventory against the end and interval limits, and price
  with fills for a recorded session. Runs are kept in `web/runs/` (not tracked).
- **Dataset tab:** prices, the gap between each formula product and its settlement formula
  (C - 2A, D - 2B, E - (C + D)), moves, volatility, correlations.
- **R1 backtest / R1 arena / R1 sim-arena tabs:** the Round 1 tools (two products, organisers' engine).

## Contents

| Path | What it is |
| --- | --- |
| `round2/` | Round 2 data, organisers' R2 kit files, our simulator, strategies, opponents, ideas, experiment log |
| `round1/` | Round 1 post-mortem, organisers' results, our final bots and submission, analysis scripts |
| `tools/` | Round 1 batch tools on the organisers' engine (`backtest.py`, `compare.py`, `arena.py`, `fast_test.py`) |
| `web/` | the dashboard |
| `demo/`, `examples/`, `rfq/` | organisers' kit: simulator, example dealer, engine and SDK (`rfq/sdk.py`: `round_quote`, `round_lot`) |
| `requirements.txt`, `environment.json` | pinned packages and the submission contract |
