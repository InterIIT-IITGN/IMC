# Round 7 (branch `kalp_r6`; kit 2026-11-15, P = 2,500)

Same Round 6-9 rules and code as R6; products `K001`-`K300`, RFQ cap 280, 12 new customers, **customer horizon 4 intervals**.
What differs from R6 and why it matters: **`EDA.md`**. Every experiment and its numbers: `experiments_log.md`.
Scoring: the quadratic PS rule, as always; the linear table in `PARTICIPANTS.md` is ignored.
**Live R7 runs 100 sessions, not the 1,000 in `r7/note.md` / `r7_exchange.py`** (organisers' update via the user, 2026-11-17).
The bot does not read `NUM_SESSIONS`; the change matters for variance: the average PnL is over 100 sessions, so the
standard error of the mean is ~3x larger and the eligibility cliff (average PnL <= 0) is less forgiving.

## Folder

| Path | What |
| --- | --- |
| `../r7/` | organisers' R7 kit (Drive, 2026-11-15). `python r7/r7_demo.py --bot FILE --check-only` / `--rfq-mode zero` / `--rfq-mode max` |
| `analysis/compare_r6_r7.py` | R6 vs R7 side by side: specs, formulas, prices, RFQs, customers (accuracy, horizon), signal, events |
| `strategies/` | `_body_core.py` = the R6 final body with R7 names and horizon 4 (derived by `build.py --sync`, do not edit by hand); `make_constants.py` -> `_constants_r7.txt` (rules, vols, groups); `build.py` stamps each bot's defaults. Bots: `kalp_r7_port.py` (R6 final settings), `kalp_r7_core.py` (body defaults, arena rivals), **`kalp_r7_final.py`** (tuned, when decided) |
| `results/` | grid / run outputs |
| `perf/` | speed tools (E48): `record.py` (record a bot's callbacks in a crowded sim session), `replay.py` (time each callback, check outputs are identical), `runner_bench.py` (round trips through the organisers' `rfq.runner.Worker`) |

## Commands

```bash
python round7/strategies/build.py                        # rebuild the bots from _body_core.py (then copy kalp_r7_final.py to final_submission/)
python -m round7.perf.record --bot round7/final_submission/3089_round7.py --out out/perf/rec.pkl   # record a crowded session
python -m round7.perf.replay out/perf/rec.pkl OLD.py NEW.py --reps 3 --mem   # same outputs? time per callback, memory
python -m round7.perf.runner_bench out/perf/rec.pkl OLD.py NEW.py --calls 9000   # round trips through the real worker
python -m round6.sim.run BOT [BOT2 ...] --round r7 --source synth --sessions 16 --intervals 400
python -m round6.sim.run BOT --round r7 --source replay --intervals 289          # real R7 prices + RFQs
python -m round6.sim.grid BOT --round r7 --list '[{}, {"horizon":5}]' --sessions 16 --intervals 200
python -m round6.sim.arena_pair --round r7 --crowd racers6 --cands '{"port": ["round7/strategies/kalp_r7_port.py", {}]}'
python -m round6.sim.kit6 r7                              # refit sim/synth_r7.json after a kit update
```

The simulator is `round6/sim/` with `--round r7` (kit folder, history, roster `ROSTER_R7`, horizon 4, RFQ cap 280).

## Results (simulated, per session; `experiments_log.md`)

| | final (`kalp_r7_final`) | starter |
| --- | ---: | ---: |
| solo, 400 int, informed field (E9) | **274k** (sd 61k, p(loss) 0); 38.8k fills, 77.6M notional | 7.5k |
| history replay, 289 int (E2) | 161k (horizon 5: 144k) | |
| mixed 6-bot crowd, 100 int, last in order (E6) | 12.2k (crowd 2.1k) | |
| uninformed customers, 200 int (E5) | −2.5k ≈ 0 | |

## Status

- [x] Kit imported, EDA (`EDA.md`), sim round-selectable, synthetic model refitted on `r7_data.csv`
- [x] Port of the R6 final: pre-flight passes; R7 replay 100 int: port 42.2k vs unported R6 final 8.6k vs starter 1.8k (E1)
- [x] Tuning on synthetic R7 (horizon E3, book/capacity E4, flow bonuses E8), replay confirmation (E2), mixed crowd arena (E6),
      robustness (E5): the R6 final's settings hold; horizon 4 is worth +10 % vs the R6 value on the real history
- [x] **`kalp_r7_final.py` -> `final_submission/3089_round7.py`** (2026-11-15); pre-flight, zero / max RFQ demos clean (E7)
- [x] **Final rebuilt with flow budget F1 (loss_frac 0.35, boost_max 20)** (2026-11-17, E46-E47); previous in `final_submission/candidates/`
- [x] **Speed and memory work, same outputs** (2026-11-17, E48): BLAS pinned to one thread inside the bot (hedge 13.3 -> 3.1 ms
      per round trip if live leaves numpy threaded), GC freeze, vectorised quote rounding, race-path bookkeeping deferred;
      52k replayed callbacks identical, sims identical, pre-flight passes. E49: 516-session shared arena, new vs pre-speed -165 (se 577) = noise; F2/F3 flow variants cost PnL, so the final stays F1. Previous file: `candidates/3089_round7_prev_pre_speed.py`.
      The body now differs from R6's, so `build.py --sync` needs `--force`
- [ ] Before the deadline: re-pull the Drive folder for kit changes (`python round7/strategies/make_constants.py && python
      round7/strategies/build.py --sync` if `r7/` changed), a real-time demo against teammates' bots, commit
