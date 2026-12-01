"""Customer clearing edges of a real-time run, against the exact clean price, beside the live R7 table.

    python round9/analysis/edge_report.py round9/results/bt9_k1 [--max 20] [--round r9]

edge = dealer's price vs the clean (impact-free) price at the match, bps, + = good for the dealer. Customer trades fill at
the close of the interval; the row of the clean path is the one (around 10k) that best explains that interval's screens.
mark = clean move in the dealer's favour over the next (horizon - 1) intervals. Products hit by a price event (and the
formulas on them) are skipped. Diagnostic only: PnL and points decide.
"""
import argparse
import glob
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from round8.backtest.gen_session import TICKS, Fit  # noqa: E402
from round9.analysis.batch_diag import clean_path  # noqa: E402

NB = [0, 200, 400, 800, 1600, 4000, 10000, 1e12]


def one(d, fit, rn):
    P, truth = clean_path(d, fit, rn)
    h = truth["hidden"]
    H = int(h["HORIZON_INTERVALS"])
    ro = h["ROSTER"]
    col = {p: i for i, p in enumerate(fit.products)}
    t = pd.read_csv(os.path.join(d, "trades.csv"),
                    usecols=["interval_id", "dealer_id", "counterparty", "customer_id", "product_id", "side", "quantity",
                             "price", "reference_price"])
    t = t[t.counterparty != "exchange"].copy()
    t["quantity"] = t.quantity.round().astype(int)     # trades.csv writes floats
    hit = set()
    ev = os.path.join(d, "events.csv")
    if os.path.exists(ev):
        hit = set(pd.read_csv(ev).product_id)
        while True:                                   # formulas of formulas
            new = {f for f, legs in fit.rules.items() if hit & set(legs)} - hit
            if not new:
                break
            hit |= new
    t = t[~t.product_id.isin(hit)]
    j = t.product_id.map(col).to_numpy()
    LP = np.log(P)
    ref = np.log(t.reference_price.to_numpy())
    k = t.interval_id.to_numpy()
    row = np.zeros(len(t), dtype=int)
    for kk in np.unique(k):
        idx = np.nonzero(k == kk)[0]
        cand = [r for r in range(TICKS * kk - 3, TICKS * kk + 3) if 0 <= r < len(P)]
        row[idx] = min(cand, key=lambda r: np.median(np.abs(ref[idx] - LP[r, j[idx]])))
    sg = np.where(t.side == "BUY", 1.0, -1.0)          # the dealer's side
    C = LP[row, j]
    fut = LP[np.minimum(row + TICKS * (H - 1), len(P) - 1), j]
    t["edge"] = -sg * (np.log(t.price.to_numpy()) - C) * 1e4
    t["mark"] = sg * (fut - C) * 1e4
    t["notional"] = t.quantity * t.price
    x = t.customer_id.map(ro)
    t["ctype"] = np.where(x > 0.53, "smart", np.where(x < 0.47, "dumb", "normal"))
    t["nb"] = pd.cut(t.notional, NB, right=False, labels=[f"{int(v)}+" for v in NB[:-1]]).astype(str)
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--max", type=int, default=20)
    ap.add_argument("--round", default="r9")
    a = ap.parse_args()
    fit = Fit(a.round)
    dirs = [d for d in sorted(glob.glob(os.path.join(a.out, "s*")))
            if os.path.exists(os.path.join(d, "summary.json")) and os.path.exists(os.path.join(d, "trades.csv"))][:a.max]
    if not dirs:
        sys.exit("no completed sessions")
    t = pd.concat([one(d, fit, a.round) for d in dirs])
    n = len(dirs)
    live = pd.read_csv(os.path.join(ROOT, "round8/analysis/live/summary_r7/rfq_market.csv")).set_index(["ctype", "quantity"])
    print(f"# {a.out}: {n} session(s), event products skipped\n\n## Winning edge, bps: this run | live R7")
    for key, g in t.groupby(["ctype", "quantity"]):
        q = np.percentile(g.edge, [10, 50, 90])
        lv = live.loc[key]
        print(f"{key[0]:7s} size {key[1]:2d}  mean {g.edge.mean():7.1f}  p10/50/90 {q[0]:7.1f} {q[1]:6.1f} {q[2]:6.1f}   |  "
              f"{lv['mean']:7.1f}  {lv['10%']:7.1f} {lv['50%']:6.1f} {lv['90%']:6.1f}")
    bots = sorted(t.groupby("dealer_id"), key=lambda kv: -len(kv[1]))
    print("\n## Per bot and session: fills, notional, edge and markout (bps of notional), net = edge + markout")
    for b, g in bots:
        w = g.notional
        net = float(((g.edge + g.mark) * w).sum() / 1e4 / n)
        print(f"{b:12s} fills {len(g) / n:7.0f}  notional {w.sum() / n / 1e6:6.2f}M  edge {np.average(g.edge, weights=w):6.1f}  "
              f"mark {np.average(g.mark, weights=w):+6.1f}  net {net:9,.0f}  per fill {net / (len(g) / n):6.2f}")
    print("\n## Fills per session by notional bucket @ mean net per fill (currency)")
    for b, g in bots[:14]:
        g = g.assign(v=(g.edge + g.mark) * g.notional / 1e4)
        print(f"{b:12s} " + " | ".join(f"{nb} {len(s) / n:.0f} @ {s.v.mean():+.2f}"
                                       for nb, s in sorted(g.groupby("nb"), key=lambda kv: int(kv[0].rstrip('+')))))


if __name__ == "__main__":
    main()
