# Round 1 (finished)

| Path | What |
| --- | --- |
| [`POSTMORTEM.md`](POSTMORTEM.md) | how the field beat us and what it means for Round 2 |
| [`results/`](results/) | the organisers' results: `total_pnl.csv`, `timeouts.csv`, and per session the prices, RFQs, trades, settlement and final PnL |
| [`analysis/`](analysis/) | scripts behind the post-mortem (run from the repo root; they default to `round1/results`) |
| [`final_submission/`](final_submission/) | what we submitted (`3089_Bot.py`, based on `kalp_v6_round1.py`) and its write-up |
| [`strategies/`](strategies/) | final Round 1 bot of each author: `kalp_v6_round1.py`, `raj_v4_round1.py`, `hem_round1_v3.py`, and the organisers' baseline `my_strategy.py` |
| [`explanations/`](explanations/) | strategy write-ups, the R1 experiments log and backtesting protocol |
| [`sim_arena/`](sim_arena/) | the 22 placeholder rival bots used by the dashboard's sim-arena tab (two products, A and B) |

Superseded bots were removed on 2026-10-23: `kalp_round1` to `kalp_v5_round1`, `raj_v1` to `raj_v3`,
`round1_hem_v1`, `round1_hem_v2`. They are in git history (commit `ede82f1`), e.g.
`git show ede82f1:strategies/round1/kalp_v5_round1.py`.

Round 1 bots are written for products A and B (B settles at 2A). They do not run correctly on Round 2's five products.
