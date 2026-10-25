# Round 2

| Path | What |
| --- | --- |
| [`data/`](data/) | organisers' `r2_data.csv` (1,201 rows, 0.5 s steps) and `r2_settlement_rules.csv` |
| [`kit/`](kit/) | organisers' R2 kit files: `r2_exchange.py` (limits, fees, penalties), `r2_participant.py` (starter bot), `r2_demo.py`. They need a newer kit engine we do not have; read them for the rules, run bots with `sim/` |
| [`sim/`](sim/) | our R2 simulator: `r2sim.py` (engine with two-tier limits, prices, customers incl. toxic, rival field), `run.py` (batch CLI), `sweep.py` (parameter sweeps with sd / losing share / utilisation), `arena.py` (many-bot tournament, `run_arena()` API for the website), `synth_data.py` (synthetic price scenarios fitted to `r2_data.csv`: `base`, `uncertain`, `stress`, `calm`; CSV export), `robustness.py` (bots x scenarios x rival populations, PnL sd / losing share / eligibility), `test_sim.py`, `test_arena.py` |
| [`strategies/`](strategies/) | our R2 bots (`kalp_r2_v1..v7`, `harsh_r2_v1..v2`, `hem_r2_v1..v2`), and `kalp_harsh_r2_v1.py` (harsh v1 + four optional features, [notes](explanations/kalp_harsh_r2_v1.md)); see [v2's Hem comparison and research](explanations/harsh_r2_v2.md), [frozen benchmark](reports/harsh_r2_v2_benchmark.md), and [v1 research](explanations/harsh_r2_v1.md) |
| [`opponents/`](opponents/) | 8 rival archetypes for arenas (see its README) |
| [`explanations/`](explanations/) | write-ups per strategy, `TEMPLATE.md` |
| [`IDEAS.md`](IDEAS.md) | strategy ideation: where our edge comes from and what to build next |
| [`experiments_log.md`](experiments_log.md) | every experiment with its numbers |

## Rules (organisers, confirmed 2026-10-22)

50 RFQs per interval (sizes 2/4/10, equal probability), 20 intervals per session, 100 sessions.

| Product | Settles at | End limit | Interval limit | Penalty/unit | Fee/unit |
| --- | --- | ---: | ---: | ---: | ---: |
| A | last price | 50 | 100 | 1.0 | 0.01 |
| B | last price | 50 | 100 | 0.5 | 0.01 |
| C | 2A | 25 | 50 | 2.0 | 0.02 |
| D | 2B | 25 | 50 | 1.0 | 0.02 |
| E | C + D = 2A + 2B | 20 | 40 | 3.0 | 0.03 |

Interval limits are checked at every interval boundary, before matching; end limits once, at settlement.
Exchange trades that go further beyond the interval limit are rejected; customer fills may cross either.
**Check these against the live exchange's `market["products"]`** when it is available.

## Commands (from the repo root)

```bash
# simulator tests (about 1 s)
python round2/sim/test_sim.py

# one bot, 100 synthetic sessions against the "mixed" rival field
python round2/sim/run.py round2/strategies/kalp_r2_v4.py --sessions 100

# paired comparison of versions / parameters on identical sessions, every rival field
python round2/sim/run.py round2/strategies/kalp_r2_v2.py round2/strategies/kalp_r2_v4.py --field all
python round2/sim/run.py 'round2/strategies/kalp_r2_v4.py:{"kappa": 0.8}' round2/strategies/kalp_r2_v4.py

# toxic and normal customers: every situation (clean, light, heavy, regime, fast, slow, pool, anon)
python round2/sim/run.py round2/strategies/kalp_r2_v4.py --toxic all --field medium

# confirm on the organisers' price history instead of synthetic paths
python round2/sim/run.py round2/strategies/kalp_r2_v4.py --source replay

# parameter sweep with risk metrics (mean, sd, 5th percentile, losing share, limit utilisation)
python round2/sim/sweep.py round2/strategies/kalp_r2_v4.py --grid '{"gamma": [2e-5, 5e-5, 1e-4]}' --field medium,tight

# tournament arena (round2/sim/arena.py): 20-40 bots, scenario sweeps, leaderboard, head-to-head
python round2/sim/arena.py --dir round2/candidates --mode heats --heat-size 8 --field medium,tight --toxic "clean;heavy" --sessions 60 --dump out/arena.json
python round2/sim/arena.py botA.py botB.py --mode pit --field none          # everyone in one pit, same RFQs
# synthetic price scenarios (arena and points accept --source synth:uncertain | synth:stress | synth:calm)
python round2/sim/synth_data.py check
python round2/sim/robustness.py botA.py botB.py --scenarios replay,uncertain,stress,calm --pops r1like,competitive --sessions 200
python round2/sim/test_arena.py                                             # arena tests

# arena: bots compete for the same RFQs
python round2/sim/run.py round2/strategies/kalp_r2_v4.py round2/opponents/op_learner.py round2/opponents/op_formula_tight.py --arena --field none

# pre-flight check of a submission (imports, timing, return types)
python demo/run_demo.py --bot round2/strategies/kalp_r2_v4.py --data round2/data/r2_data.csv --rules round2/data/r2_settlement_rules.csv --check-only
```

Dashboard: `python web/server.py`, then the **Round 2** tab (same scenarios, with charts).

Reading `run.py` output: `edge` is customer edge against the settlement-formula fair value; `inv` is
those fills marked from fair to settlement (inventory luck); `exch` is exchange trades net of fees;
`edge/u` is edge per unit filled. `--field` picks the rival scenario (`r2sim.FIELDS`), `--toxic` the
customer mix (`run.py` `TOXIC`).
