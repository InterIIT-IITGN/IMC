"""What is a PnL-for-flow trade worth in points? Apply a relative change (PnL %, orders %, notional %) to each team of
the R4 and R5 official tables in turn (the other 22 unchanged) and recompute its points under the quadratic PS rule at
P = 2,500 (Rounds 6-9).      python round7/analysis/points_tradeoff.py

Not a forecast for R7 (different rules, rivals adapt); it measures how tightly packed each ranking was in the last two
rounds, which is what decides whether a few percent moves a rank.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
P = 2500.0
TABLES = {"R4": ROOT / "r4" / "scoring.csv", "R5": ROOT / "round5" / "results_official" / "scoring.csv"}
# (label, PnL %, orders %, notional %) from round7/IDEAS_RESULTS.md (replay where available, else synthetic)
TRADES = [("order 3 / vol 10 (replay)", +3.9, -6.7, -4.7),
          ("order 4 / vol 8 (replay)", +0.8, -4.2, -3.4),
          ("order 3 / vol 3 (synthetic E8)", +5.6, -13.4, -20.8),
          ("order 10 / vol 10 (synthetic E8)", -5.1, +2.0, +11.4),
          ("q10_mult 0.5 (replay)", +1.5, -4.1, -6.8)]


def points(pnl, orders, notional, weightP=P):
    n = len(pnl)

    def score(values, eligible, w):
        out = np.zeros(n)
        vals = sorted(set(values[eligible]), reverse=True)        # dense ranking, r = 0 for the best
        rank = {v: i for i, v in enumerate(vals)}
        for i in np.where(eligible)[0]:
            out[i] = ((n - rank[values[i]]) / n) ** 2 * w
        return out

    pos = pnl > 0
    flow = pos & (orders > 0)
    return score(pnl, pos, weightP) + score(notional, flow, weightP / 2) + score(orders, flow, weightP / 2)


def main():
    for name, path in TABLES.items():
        t = pd.read_csv(path)
        pnl = t.mean_pnl.to_numpy(float); od = t.customer_orders.to_numpy(float); nt = t.customer_notional.to_numpy(float)
        base = points(pnl, od, nt)
        t["pts"] = base
        srt = np.sort(pnl[pnl > 0])[::-1]
        gaps = (srt[:-1] / srt[1:] - 1) * 100
        osr = np.sort(od[od > 0])[::-1]; ogap = (osr[:-1] / osr[1:] - 1) * 100
        nsr = np.sort(nt[nt > 0])[::-1]; ngap = (nsr[:-1] / nsr[1:] - 1) * 100
        print(f"\n===== {name}: gap to the next team below, percent (median; top-10 median)")
        print(f"  PnL      {np.median(gaps):7.1f}  {np.median(gaps[:10]):7.1f}")
        print(f"  orders   {np.median(ogap):7.1f}  {np.median(ogap[:10]):7.1f}")
        print(f"  notional {np.median(ngap):7.1f}  {np.median(ngap[:10]):7.1f}")
        me = int(np.where(t.team == 3089)[0][0])
        real = (od >= 1000) & (pnl > 0)              # teams that actually compete for flow
        print(f"  teams with >= 1,000 orders and positive PnL: {int(real.sum())}; us: PnL rank {int((pnl > pnl[me]).sum()) + 1}, "
              f"orders {int(od[me])}, points at P=2500: {base[me]:.0f}")
        print(f"  {'trade':34s} {'mean d(points), flow teams':>27s} {'share better':>13s} {'worst':>7s} {'best':>6s} {'us':>6s}")
        for label, dp, do, dn in TRADES:
            d = np.zeros(len(t))
            for i in range(len(t)):
                a, b, c = pnl.copy(), od.copy(), nt.copy()
                a[i] *= 1 + dp / 100; b[i] *= 1 + do / 100; c[i] *= 1 + dn / 100
                d[i] = points(a, b, c)[i] - base[i]
            x = d[real]
            print(f"  {label:34s} {x.mean():27.1f} {np.mean(x > 0):13.2f} {x.min():7.0f} {x.max():6.0f} {d[me]:6.0f}")


if __name__ == "__main__":
    main()
