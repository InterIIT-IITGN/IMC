"""Paired parameter sweep: each V5 variant plays the SAME seeds in its own session against the same opponents
(Harsh v1 + V4 + rivals by default), so variants never compete with each other.

    python -m round4.v5.sweep --variants '{"horizon":6}' '{"horizon":24}' --scen local --pops competitive \
        --sessions 4 --seed 1000000
Selection seeds only (>= 1,000,000). Prints, per variant: V5 squared/linear points, PnL, exchange-book PnL, orders,
notional, ranks, and the same for Harsh in those sessions.
"""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import time

import numpy as np

from round4.v5.run import task, summarize

OPP = [("harsh", "round4/strategies/harsh_r4_v1.py", {}), ("v4", "round4/strategies/raj_r4_v4.py", {})]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", nargs="+", default=["{}"])
    ap.add_argument("--bot", default="round4/strategies/raj_r4_v5.py")
    ap.add_argument("--scen", default="local")
    ap.add_argument("--pops", default="competitive")
    ap.add_argument("--field", default="team")
    ap.add_argument("--sessions", type=int, default=4)
    ap.add_argument("--seed", type=int, default=1_000_000)
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--solo", action="store_true", help="no Harsh/V4 opponents")
    a = ap.parse_args()
    opp = [] if a.solo else OPP
    tasks, keys = [], []
    for vi, v in enumerate(a.variants):
        prm = json.loads(v)
        bots = [("v5", a.bot, prm)] + opp
        for s in a.scen.split(","):
            for p in a.pops.split(","):
                for i in range(a.sessions):
                    tasks.append((s, p, a.seed + i, bots, a.field, a.intervals))
                    keys.append(vi)
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        res = list(ex.map(task, tasks))
    print(f"{len(tasks)} sessions in {time.time() - t0:.0f} s")
    names = ["v5"] + [o[0] for o in opp]
    for vi, v in enumerate(a.variants):
        cells = {}
        for k, (s, p, seed, d, _) in zip(keys, res):
            if k == vi:
                cells.setdefault((s, p), []).append(d)
        agg = {n: [] for n in names}
        for c, rows in cells.items():
            sm = summarize(rows, names)
            for n in names:
                agg[n].append(sm["bots"][n])
        line = []
        for n in names:
            b = agg[n]
            line.append(f"{n}: sq {np.mean([x['sq'] for x in b]):5.0f} lin {np.mean([x['lin'] for x in b]):5.0f} "
                        f"pnl {np.mean([x['pnl'] for x in b]):7.0f} sd {np.mean([x['pnl_sd'] for x in b]):6.0f} ex {np.mean([x['exch_pnl'] for x in b]):7.0f} "
                        f"ord {np.mean([x['orders'] for x in b]):5.0f} not {np.mean([x['notional'] for x in b]) / 1e6:5.2f}m "
                        f"rk {[x['rk'] for x in b][0] if len(b) == 1 else ''}")
        print(f"{v:40s} | " + " | ".join(line))


if __name__ == "__main__":
    main()
