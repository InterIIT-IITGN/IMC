"""Points estimate for arena candidates: each candidate's PnL / fills / notional ratios against the baseline (Kalp's
final, which reproduces our live R6 numbers in the mixed6 / war x4 field, round7 E46) applied to our row of the real R6
table, the other 22 teams unchanged, quadratic PS rule (P = 2,500). Uses round7/analysis/r6_points_whatif.points.

    python round7/raj/points_from_arena.py round7/raj/results/arena1.json [--base final]
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "round7" / "analysis"))
from r6_points_whatif import points  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("arena")
    ap.add_argument("--base", default=None, help="candidate to use as the live-R6 baseline")
    ap.add_argument("--base-stats", default="101200,1647,3960000",
                    help="PnL,fills,notional of the R6-settings bot on the same seeds/field (round7 E46: 11 x 400, seeds 8600)")
    a = ap.parse_args()
    d = json.loads(Path(a.arena).read_text())
    res = {r["cand"]: r for r in d["rows"]}
    t = pd.read_csv(ROOT / "r6" / "total_pnl.csv")
    pnl = t.mean_pnl.to_numpy(float); od = t.customer_trades.to_numpy(float); nt = t.customer_notional.to_numpy(float)
    me = int(np.where(t.team == 3089)[0][0])
    x, y, z = points(pnl, od, nt)
    base_pts = x[me] + y[me] + z[me]

    def stats(name):
        r = res[name]
        return float(r["pnl"]), float(r["fills"]), float(r["notional"])
    b = stats(a.base) if a.base else tuple(float(v) for v in a.base_stats.split(","))
    print(f"R6 actual (us): {base_pts:.0f} points; live-R6 baseline {a.base or 'E46 R6-settings bot'} in the arena: PnL {b[0]:.0f}, fills {b[1]:.0f}, notional {b[2]:.0f}")
    print(f"{'candidate':14s} {'PnL':>8s} {'xPnL':>6s} {'xfills':>7s} {'xnotl':>6s} {'PnL pts':>8s} {'vol':>5s} {'ord':>5s} {'total':>6s} {'diff':>6s}")
    for name in res:
        s = stats(name)
        fp, fo, fn = s[0] / b[0], s[1] / b[1], s[2] / b[2]
        p2, o2, n2 = pnl.copy(), od.copy(), nt.copy()
        p2[me] *= fp; o2[me] *= fo; n2[me] *= fn
        x2, y2, z2 = points(p2, o2, n2)
        tot = x2[me] + y2[me] + z2[me]
        print(f"{name:14s} {s[0]:8.0f} {fp:6.2f} {fo:7.2f} {fn:6.2f} {x2[me]:8.0f} {y2[me]:5.0f} {z2[me]:5.0f} {tot:6.0f} {tot - base_pts:+6.0f}")


if __name__ == "__main__":
    main()
