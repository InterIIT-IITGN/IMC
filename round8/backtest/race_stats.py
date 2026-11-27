"""Who reaches the exchange first at each interval's open, from the backtester's trades.csv (exchange trades, time_utc).

    python round8/backtest/race_stats.py round8/results/bt_v1 [--us bhavay]

Per dealer, over every session folder: the share of intervals in which its first exchange trade of the interval was the earliest
of all dealers (among intervals where it traded), the median and 90th percentile lag behind the first trader (ms), how many
intervals it traded in, and its exchange units and walk-the-book cost per unit. Also the worker CPU seconds from summary.json.
"""
import argparse
import collections
import csv
import json
from datetime import datetime
from pathlib import Path

import numpy as np


def parse(t):
    return datetime.fromisoformat(t).timestamp()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    a = ap.parse_args()
    first = collections.Counter(); traded = collections.Counter(); lags = collections.defaultdict(list)
    units = collections.Counter(); cpu = collections.defaultdict(list)
    n_sessions = 0
    for sdir in sorted(Path(a.out).glob("s*")):
        if not (sdir / "trades.csv").is_file() or not (sdir / "summary.json").is_file():
            continue
        n_sessions += 1
        s = json.loads((sdir / "summary.json").read_text())
        for k, v in (s.get("proc_cpu_s") or {}).items():
            if k.startswith("worker:"):
                cpu[k[7:]].append(v)
        by = collections.defaultdict(dict)               # interval -> dealer -> first exchange trade time
        with open(sdir / "trades.csv", newline="") as f:
            for r in csv.DictReader(f):
                if r["counterparty"] != "exchange":
                    continue
                k, d, t = int(r["interval_id"]), r["dealer_id"], parse(r["time_utc"])
                units[d] += float(r["quantity"])
                if d not in by[k] or t < by[k][d]:
                    by[k][d] = t
        for k, ds in by.items():
            t0 = min(ds.values())
            for d, t in ds.items():
                traded[d] += 1
                lags[d].append(1000 * (t - t0))
                if t == t0:
                    first[d] += 1
    print(f"{a.out}: {n_sessions} sessions\n")
    print(f"{'dealer':14} {'intervals':>9} {'first %':>8} {'lag p50':>9} {'lag p90':>9} {'ex units':>10} {'worker CPU s':>13}")
    for d in sorted(traded, key=lambda d: -first[d] / traded[d]):
        L = np.array(lags[d])
        c = f"{np.mean(cpu[d]):.0f}" if cpu.get(d) else ""
        print(f"{d[:14]:14} {traded[d]:>9} {100 * first[d] / traded[d]:>7.1f}% {np.median(L):>7.0f}ms {np.percentile(L, 90):>7.0f}ms "
              f"{units[d]:>10,.0f} {c:>13}")


if __name__ == "__main__":
    main()
