"""Paired variant sweep on Raj's independent generator (round4/sim/synthetic.py via round4/sim/arena.py).

Each variant of BOT plays with Harsh v1 and V4 (3 seats, no fillers) on the same seeds.
    python -m round4.v5.raj_sweep --scenario basis_walk --variants '{}' '{"impact":0}' --seed 3500000 --repeats 4
Selection seeds only; never the validation blocks.
"""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import statistics

from round4.sim.arena import run_session

OPP = [{"name": "harsh", "path": "round4/strategies/harsh_r4_v1.py", "params": {}},
       {"name": "v4", "path": "round4/strategies/raj_r4_v4.py", "params": {}}]


def job(t):
    bot, prm, scen, seed, rot = t
    bots = [{"name": "v5", "path": bot, "params": prm}] + OPP
    return run_session(bots, start=0, seed=seed, intervals=100, rotate=rot, source="synth", scenario=scen, rfqs=50)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bot", default="round4/strategies/raj_r4_v5.py")
    ap.add_argument("--scenario", default="basis_walk")
    ap.add_argument("--variants", nargs="+", default=["{}"])
    ap.add_argument("--seed", type=int, default=3_500_000)
    ap.add_argument("--repeats", type=int, default=4)
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    tasks = [(a.bot, json.loads(v), a.scenario, a.seed + i, i) for v in a.variants for i in range(a.repeats)]
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        res = list(ex.map(job, tasks))
    for vi, v in enumerate(a.variants):
        rows = res[vi * a.repeats:(vi + 1) * a.repeats]
        line = []
        for n in ("v5", "harsh", "v4"):
            pn = [r["dealers"][n]["pnl"] if "dealers" in r else r[n]["pnl"] for r in rows]
            line.append(f"{n} {statistics.mean(pn):9.0f} (losses {sum(x < 0 for x in pn)})")
        print(f"{a.scenario:10s} {v:45s} " + "  ".join(line))


if __name__ == "__main__":
    main()
