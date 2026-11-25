# How to test bots: the real-time backtester ONLY

**Rule (team decision, 2026-11-26).** Every comparison, tuning step, idea test or submission decision for Rounds 8-9 is made in
the **real-time backtester** `round8/backtest/` and nowhere else. The fast simulator (`round6/sim/` and every script that ran
it: `round8/analysis/arena8.py`, `tune8.py`, `screen8.py`, `ideas_fast.py`, `live_fast.py`, the round 7 arenas and the
`round7/perf` recordings) has been **deleted from the repository**. Do not rebuild it, do not restore it from git history, do not
write a new offline / numpy / "fast" engine, arena, sweep or replay to rank bots, and do not use the older rounds' simulators
(`round2/sim` ... `round5/sim`; other rules, other products) for R8 or later.

## Why

The fast simulator ranked bots the wrong way round. It has no latency: every order fills at the price the bot saw. Bots
that earn from fast trades inside the interval (the harsh_r8_v1 / best_r8 family: ~130k exchange trades a session) looked
far better there than in real time.
- E13 (fast sim): harsh_v1 +20.9k over raj_v3 (t +2.7), best_r8 a further +13.5k.
- Real time (100 sessions, E14): raj_v3 +15.8k over harsh_v1 (t +5.0), +4.6k over best_r8, and 1st on points.
- E17 (real time): raj_v3 again ahead of every best_r8 variant.
- Ideas looked good in the simulator and vanished in real time. Example: refusing smart customers was +16-20k (t +3) in the fast
  sim and +1-2k (t +0.3) in real time.

**Results produced with the fast simulator must not be used to rank or choose bots.** That covers E1-E5, the tune8 stages
(`round8/results/tune/`, `*_tuned.py` picks), `round8/results/screen/`, the E13 arena (`arena_e13/`), and the fast-sim parts of
E15 / E17 (`results/ideas/fast.json`, `results/live/fast.json`).

## The real-time backtester (what to use)

It runs one Docker container per session, copying the organisers' live job. The kit's exchange and runner are used unmodified,
with 6 CPUs, Python 3.12.13, numpy 2.3.5 and BLAS on 1 thread. It adds a random broadcast order and fresh 400-interval sessions
fitted on the R8 history. The field is 23 bots, and results are scored with the PS points rule. Details are in
`round8/backtest/README.md`.

```
python3 round8/fields/make_bt_field.py round8/fields/bt_X.json 'name=round8/strategies/FILE.py' 'name2=FILE:{"param": 1}' ...
python3 round8/backtest/backtest.py run --field round8/fields/bt_X.json --sessions 1 --intervals 12 --out OUT_smoke   # smoke test first
setsid nohup python3 round8/backtest/backtest.py run --field round8/fields/bt_X.json --sessions 100 --parallel 5 \
    --seed0 SEED --out round8/results/bt_X --boot 0 > round8/results/bt_X.log 2>&1 < /dev/null &
python3 round8/backtest/backtest.py report --out round8/results/bt_X --us NAME
docker run --rm -v $PWD:/work -w /work imc-r8-sim python round8/backtest/full_table.py round8/results/bt_X   # full table
python3 round8/analysis/ideas_rt_pairs.py round8/results/bt_X                                               # paired diffs
```

(`imc-r8-sim` is only a Python image with numpy / pandas for analysis scripts; it has nothing to do with the deleted simulator.)

## Protocol

1. **Fields.** Put at most ~10 candidates in one field. The crowd (6 `kalp_r8_core` bots) and impact dealers fill the rest of
   the 23 (`make_bt_field.py` does this). If all 23 bots are near-clones, every bot loses money (E10).
2. **Pairing.** Compare variants inside the same field, on the same seeds. Report paired PnL differences with se and t, and the
   change in orders and customer notional, not only means.
3. **Sessions.** Use 100 sessions for a decision; a session's PnL sd is ~30-60k. 20-30 sessions are only a progress check. Run 5
   sessions at a time (~35 min each, so 100 sessions take ~12 h).
4. **Settings.** Use the kit's impact half-lives (`HALF_LIFE_MULT` 1.0; the live R6 / R7 logs match the kits, see
   `round8/analysis/live/hl_estimate.py`). Use the live R7 impact cap: `--hidden '{"IMPACT_CAP": [0.002, 0.010]}'`.
5. **Machine hygiene.** The machine is shared, and real-time results are only valid on a quiet one.
   - Before starting, check `uptime`, `top` and `docker ps`. Run nothing heavy beside a real-time backtest: the live job has no
     neighbours.
   - After every run, check each session's health in `summary.json`: tick lateness p50 / p99, the bots' reaction latency,
     stops, disconnects, slow warnings. Use `full_table.py`, or the per-session check used for E17.
   - Move sessions that another user's activity disturbed into `round8/results/<run>_excluded/`, with a README saying why.
     `backtest.py run` skips only sessions that have a `summary.json`, so re-running the same command replays those seeds.
   - For reference: E12 on a quiet machine had tick p50 16.7 ms; above ~30 ms, race-sensitive results are suspect.
6. **Before submission.** Pre-flight on the live numpy:
   `docker run --rm -v $PWD:/work:ro -w /work -e HOME=/tmp imc-r8-backtest python r8/r8_demo.py --bot FILE --check-only`.
   Also run the 0 and max RFQ modes.
7. **Record** every run in `round8/experiments_log.md`: field, seeds, sessions, machine health, the full table and the paired
   differences.
