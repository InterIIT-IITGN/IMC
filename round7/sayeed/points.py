"""What would an arena result have scored on the real Round 6 table? (no pandas)

Each candidate's PnL / fills / notional are taken as ratios to a baseline bot whose arena numbers reproduce our
live R6 result (the R6-settings bot in the mixed6 / war x4 field: PnL 101.2k, 1,647 fills, 3.96M notional per
session). Those ratios scale our row of r6/total_pnl.csv; the other 22 teams stay as they were. Points use the
team's quadratic rule (round7/analysis/r6_points_whatif.py): ((N - rank) / N)^2 x 2,500 for PnL, x 1,250 each for
customer notional and customer orders, among teams with PnL > 0.

    python round7/sayeed/points.py ARENA.json [--base NAME | --base-stats PNL,FILLS,NOTIONAL] [--us 3089]
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
P = 2500.0


def points(pnl, orders, notional):
    n = len(pnl)

    def score(v, el, w):
        out = np.zeros(n)
        rank = {x: i for i, x in enumerate(sorted(set(v[el]), reverse=True))}
        for i in np.where(el)[0]:
            out[i] = ((n - rank[v[i]]) / n) ** 2 * w
        return out
    pos = pnl > 0
    fl = pos & (orders > 0)
    return score(pnl, pos, P), score(notional, fl, P / 2), score(orders, fl, P / 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("arena")
    ap.add_argument("--base", default=None)
    ap.add_argument("--base-stats", default="101200,1647,3960000")
    ap.add_argument("--us", default="3089")
    a = ap.parse_args()
    rows = json.loads(Path(a.arena).read_text())["rows"]
    res = {r["cand"]: (float(r["pnl"]), float(r["fills"]), float(r["notional"])) for r in rows}
    with open(ROOT / "r6" / "total_pnl.csv", newline="") as f:
        t = list(csv.DictReader(f))
    pnl = np.array([float(r["mean_pnl"]) for r in t])
    od = np.array([float(r["customer_trades"]) for r in t])
    nt = np.array([float(r["customer_notional"]) for r in t])
    me = [r["team"] for r in t].index(a.us)
    b = res[a.base] if a.base else tuple(float(v) for v in a.base_stats.split(","))
    x, y, z = points(pnl, od, nt)
    print(f"R6 actual: {x[me] + y[me] + z[me]:.0f} points. Baseline in the arena: PnL {b[0]:.0f}, fills {b[1]:.0f}, notional {b[2]:.0f}")
    print(f"{'candidate':14s} {'PnL':>8s} {'fills':>6s} {'notional':>9s} {'xPnL':>5s} {'xfill':>6s} {'xnotl':>6s}"
          f" {'PnL pts':>8s} {'volume':>7s} {'orders':>7s} {'total':>6s}")
    for name, s in res.items():
        p2, o2, n2 = pnl.copy(), od.copy(), nt.copy()
        p2[me] *= s[0] / b[0]; o2[me] *= s[1] / b[1]; n2[me] *= s[2] / b[2]
        x2, y2, z2 = points(p2, o2, n2)
        print(f"{name:14s} {s[0]:8.0f} {s[1]:6.0f} {s[2]:9.0f} {s[0] / b[0]:5.2f} {s[1] / b[1]:6.2f} {s[2] / b[2]:6.2f}"
              f" {x2[me]:8.0f} {y2[me]:7.0f} {z2[me]:7.0f} {x2[me] + y2[me] + z2[me]:6.0f}")


if __name__ == "__main__":
    main()
