# Round 9 real-time backtest: how to run it (Linux workstation, Docker)

Status 2026-11-30: smoke-tested on a laptop (tests, pre-flight, 12-interval session), no results yet. `run_k2.sh` runs all checks first and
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

`kalp_r9_v1` (built by `round9/strategies/make_kalp.py` from `raj_r9_v3`), in a field whose rivals quote as deep as live R7
(`round9/fields/make_live_field.py`). Candidates: `raj_v3` (base), `k_same` (all options off: must match raj_v3 within noise),
`k_deep` (quotes to -200 bps), `k_key` (clearing prices learned per customer class and order size), `k_deepkey` (both),
`k_all` (both + rivals' edge vs our alpha). 30 sessions are a progress check; a submission decision needs 100 (`round8/TESTING.md`).
