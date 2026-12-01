# Round 9 real-time backtest: how to run it (Linux workstation, Docker)

Status 2026-11-30: field K2 has not been run yet (an earlier K1 smoke session passed). `run_k2.sh` runs all checks first and
stops at the first failure. Deadline for the R9 submission: 4 December 2026. One session takes ~35 min.

```
git fetch origin && git checkout kalp_r9          # offline machine: git bundle (see below)
python3 round8/backtest/backtest.py build         # only if the image imc-r8-backtest is missing (needs internet)
docker build -t imc-r8-sim -f round9/backtest/Dockerfile round9/backtest      # only if imc-r8-sim is missing
uptime; docker ps                                 # the machine must be quiet: results are timing-sensitive
mkdir -p out
setsid nohup bash round9/backtest/run_k2.sh > out/k2.log 2>&1 < /dev/null &
tail -f out/k2.log
```

- Defaults: 30 sessions, 4 at a time (6 CPUs each, needs ~26 free cores), seeds 990000.. Change with `SESSIONS=100 PAR=5 bash ...`.
  Fewer cores: PAR = (cores - 2) / 6.
- The machine stops half way: run the same command again, finished sessions are skipped.
- Progress, any time: `python3 round8/backtest/backtest.py report --out round9/results/bt9_k2 --us k_sk8`
- **Send back:** `out/k2.log`, `round9/results/k2_live_points.txt`, `round9/results/k2_edges.txt`, and the whole
  `round9/results/bt9_k2/` folder (git-ignored; zip it).
- Offline machine, on a laptop with the repo: `git bundle create kalp_r9.bundle origin/kalp_r9`, copy it over, then
  `git fetch kalp_r9.bundle origin/kalp_r9 && git checkout -b kalp_r9 FETCH_HEAD`.
  Images: `docker save imc-r8-backtest imc-r8-sim | gzip > images.tgz`, then `docker load < images.tgz`.

## What is tested

`kalp_r9_v1` (built by `round9/strategies/make_kalp.py` from `raj_r9_v3`) against rivals that quote as deep as live R8
(`round9/fields/make_live_field.py`). Candidates: `raj_v3` (base), `k_deep` (quotes to -400 bps, clearing prices per customer class
and order size, rivals' edge vs our alpha, capped bonuses), then `k_deep` with inventory skew 8 (`k_sk8`) or 0 (`k_sk0`), and `k_sk8`
with alpha weight 1.5 (`k_sk8q`), an adverse-fill cut (`k_cut`) or trades all interval long (`k_gap`). 30 sessions are a progress
check; a submission decision needs 100 (`round8/TESTING.md`).
