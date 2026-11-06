"""Which customers are informed? Per customer id: side-signed future move of the RFQ's product over h ticks (per unit, in the
product's per-tick sd), across all official R4 sessions with rfq + prices; t-stat over sessions.

    python round5/analysis/customer_info.py
"""
import collections, csv, glob, os
import numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
import sys; sys.path.insert(0, str(ROOT / "round5" / "analysis"))
import book_backtest as BB  # noqa: E402
IDS = BB.IDS; IDX = {k: i for i, k in enumerate(IDS)}
HS = (10, 50, 100)


def main():
    ss = [s for s in sorted(glob.glob(str(BB.D / "session_*"))) if os.path.exists(f"{s}/rfq.csv") and os.path.exists(f"{s}/exchange_prices.csv")]
    per = collections.defaultdict(lambda: collections.defaultdict(list))   # cust -> h -> per-session means
    for s in ss:
        px = list(csv.DictReader(open(f"{s}/exchange_prices.csv")))
        X = np.array([[float(r[k]) for k in IDS] for r in px]); T = len(X)
        sd = np.diff(X, axis=0).std(0) + 1e-9
        first = {}
        for i, r in enumerate(px): first.setdefault(int(r["interval_id"]), i)
        acc = collections.defaultdict(lambda: collections.defaultdict(list))
        for r in csv.DictReader(open(f"{s}/rfq.csv")):
            t = first.get(int(r["interval_id"]))
            if t is None: continue
            j = IDX[r["product_id"]]; sg = 1 if r["customer_side"] == "BUY" else -1
            for h in HS:
                if t + h < T:
                    acc[r["customer_id"]][h].append(sg * (X[t + h, j] - X[t, j]) / sd[j])
        for c, d in acc.items():
            for h, v in d.items(): per[c][h].append(np.mean(v))
    print(f"{len(ss)} sessions; customers {len(per)}")
    rows = []
    for c, d in per.items():
        v = np.array(d[50]); rows.append((v.mean() / (v.std() / np.sqrt(len(v)) + 1e-9), c, {h: np.mean(d[h]) for h in HS}, len(v)))
    rows.sort()
    for r in rows:
        print(f"  {r[1]:<8} t50 {r[0]:+6.1f}  " + "  ".join(f"h{h} {m:+.3f}" for h, m in r[2].items()) + f"  n {r[3]}")
    t = np.array([r[0] for r in rows]); print(f"  |t|>3: {np.sum(np.abs(t) > 3)} of {len(t)}")


if __name__ == "__main__":
    main()
