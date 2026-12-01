# Bench helpers (Windows-friendly, numpy only)

Run from the repo root with a Python that has numpy (pandas is optional: `round6/sim/kit6.py` and `round8/arena8.py`
fall back to the standard library). Outputs go to `round8/sayeed/tools/out/` (git-ignored).

| Script | Use |
| --- | --- |
| `r8bench.py run NAME VARS.json GEN SEED0 NSESS INTERVALS MODE [FIELD]` | paired simulator bench, one process per (variant, session), live-open semantics. GEN `r8train` / `r8` / `holdout`; MODE `bal` (balanced seats) / `last` / `first` / `unf` (uninformed customers). Up to 26 processes at once (`MAXPROC`). |
| `r8bench.py cmp NAME [BASE]` | the paired table again (base `v3` by default) |
| `mk_vars.py OUT.json name=key:val,key:val ...` | write a variants file on top of the team's v3 |
| `rt.py INTERVALS name=bot\|opp[\|bot preset\|opp preset\|seed] ...` | organisers' real-time demo, several sessions side by side; bots `v3`, `fade`; presets in the file |
| `vars/*.json` | the variant sets of the 2026-11-24 sweeps and confirmations |

Example:

    python round8/sayeed/tools/r8bench.py run c_fresh round8/sayeed/tools/vars/v_f.json r8 90000 12 400 bal
    python round8/sayeed/tools/rt.py 100 "c1=v3|v3|||1" "q1=fade|v3|||1"

The simulator has no latency: confirm anything it likes in real time before believing it (see ../README.md).
