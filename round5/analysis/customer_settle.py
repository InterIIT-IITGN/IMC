"""Do customers know the settlement value? Per customer id: share of RFQs whose side agrees with sign(settlement - exchange
price at the RFQ) and with sign(fair at mean - exchange) (the gap), over the official sessions with rfq + settlement.

    python round5/analysis/customer_settle.py
"""
import collections, csv, os, sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import book_backtest as BB  # noqa: E402
F, NB, W = BB.F, BB.NB, BB.F["W"]; IDX = {k: i for i, k in enumerate(BB.IDS)}


def main():
    ss = [s for s in BB.sessions() if os.path.exists(f"{s}/rfq.csv")]
    acc = collections.defaultdict(lambda: np.zeros(4))
    for s in ss:
        X, iv, st = BB.load(s); G = (X[:, :NB] @ W.T + F["c"]) - X; T = len(X)
        for r in csv.DictReader(open(f"{s}/rfq.csv")):
            t = (int(r["interval_id"]) - 1) * 10
            if t >= T: continue
            j = IDX[r["product_id"]]; sg = 1 if r["customer_side"] == "BUY" else -1
            a = acc[r["customer_id"]]
            a += [sg == np.sign(st[j] - X[t, j]), sg == np.sign(G[t, j]) if j >= NB else .5, 1, float(r["quantity"])]
    print(f"{len(ss)} sessions")
    for c, a in sorted(acc.items(), key=lambda kv: -kv[1][0] / kv[1][2]):
        print(f"  {c:<6} side=sign(settle - X) {a[0] / a[2]:.3f}   side=sign(gap) {a[1] / a[2]:.3f}   n {a[2]:.0f}  mean qty {a[3] / a[2]:.1f}")


if __name__ == "__main__":
    main()
