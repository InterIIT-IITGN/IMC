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

## Improvement test for pnl1 and own_base (`run_imp.sh`, field `round9/fields/bt9_imp.json`)

```
uptime; docker ps; nproc                                 # quiet machine; PAR = (free cores - 2) / 6
mkdir -p out
PAR=2 SESSIONS=24 setsid nohup bash round9/backtest/run_imp.sh > out/imp.log 2>&1 < /dev/null &
tail -f out/imp.log                                      # checks + 12-interval smoke first (~6 min), then turns of 4 sessions
```

- Stopped half way: the same command resumes (finished sessions are skipped). Seeds 940000.. (new; not paired with bt9_team).
- **Send back:** `out/imp.log`, `round9/results/bt9_imp_report.txt`, `bt9_imp_paired.txt`, `bt9_imp_live_points.txt`,
  `bt9_imp_edges.txt`, `bt9_team_decomp.txt`.

| bot | file | change | judged against |
| --- | --- | --- | --- |
| pnl1 | kalp_pnl_r9.py | `loss_frac 0.1, flow_adapt off, book_gamma 2.5` (= pnl1 of bt9_team, same code at these defaults) | raj_v3 |
| pnl_nf | | P1: no paid flow (`flow_bonus_bps 0, order_bonus 0, bonus_budget 0`) | pnl1 |
| pnl_ros | | P1 + P2: whole-history roster (`roster_set full`) | pnl_nf |
| pnl_frz | | P1 + P3: roster frozen (`prior_strength 1e6`) | pnl_nf |
| pnl_fade | | P1 + P4: post-batch overshoot fade (`fade_k 0.5`, make_fade.py's module) | pnl_nf |
| pnl_lim | | P1 + P5: book limit price at 60 % of the net gain (`book_lim 0.6`) | pnl_nf |
| own_base | kalp_own_r9.py | defaults (= own_base of bt9_team) | pnl1 |
| own_ord | | O1: points budget moved to orders (`v_flow 10, v_order 8`) | own_base |
| own_open | | O3: bigger open book (`open_eta 0.45, open_margin 1`) | own_base |
| own_tox | | O2 + O6: no bonus on RFQs worse than -25 bps (`toxic_bps 25`); in-flight orders released per batch (`ack_fix`) | own_base |

The backtester's customers are the whole-history roster, so pnl_ros has the true accuracies by construction: a gain there
overstates what to expect live. Effects below ~10k a session will not reach t = 2 in 24 sessions.
