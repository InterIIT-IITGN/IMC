# Round 9 real-time backtest: how to run it (Linux workstation, Docker)

The bot has passed its correctness checks and a 12-interval run on the kit exchange (one bot); there are NO 23-bot results yet.
Deadline for the R9 submission: 4 December 2026. One session takes ~35 min.

```
git fetch origin && git checkout kalp_r9 && git pull     # offline machine: git bundle (see below)
python3 round8/backtest/backtest.py build                # only if the image imc-r8-backtest is missing (needs internet)
docker build -t imc-r8-sim -f round9/backtest/Dockerfile round9/backtest      # only if imc-r8-sim is missing
uptime; docker ps                                        # the machine must be quiet: results are timing-sensitive
mkdir -p out
setsid nohup bash round9/backtest/run_own.sh > out/own.log 2>&1 < /dev/null &
tail -f out/own.log                                      # wait until both smoke sessions have passed (~6 min)
```

- Two fields, 24 sessions each, 4 at a time (needs ~26 free cores): about 7-8 h. `PAR` = (cores - 2) / 6. Reports after every 12.
- Stopped half way: the same command resumes. Progress: `python3 round8/backtest/backtest.py report --out round9/results/bt9_ownA --us own_base`
- **Send back:** `out/own.log`, `round9/results/own*_report.txt`, `own*_live_points.txt`, `own*_edges.txt`.
- Offline machine, on a laptop with the repo: `git bundle create kalp_r9.bundle origin/kalp_r9`, copy it over, then
  `git fetch kalp_r9.bundle origin/kalp_r9 && git checkout -b kalp_r9 FETCH_HEAD`. Images: `docker save` / `docker load`.

## What is tested

`kalp_own_r9` = `round9/strategies/own_body.py` (all the logic, written from scratch) + R9 constants (`make_own.py`). `raj_v3` is only
the yardstick; `kalp_r9_v1` (built by `make_kalp.py`) only plays the deep-quoting rivals.

- Field A (customers): `own_base`, `own_sel` (stronger order choice), `own_flow` (buys more flow), `own_pnl` (buys less).
- Field B (exchange): `own_base`, `own_open` (opening trades only), `own_calm` (fewer, pickier trades), `own_full` (fuller limits),
  `own_fade` (counts impact in our favour in full).

A submission decision needs more sessions (`round8/TESTING.md`: 100).
