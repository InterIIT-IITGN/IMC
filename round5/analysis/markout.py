"""Exchange-trade execution and mark-outs per team on the official R4 sessions: slippage vs the published row price at the
trade's price_version, and the per-unit move h versions later (in the trade's direction). Also: when inside an interval
do teams trade (versions per interval), and how far from the interval's first row.

    python round5/analysis/markout.py TEAM ...
"""
import collections, csv, sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import leader_book as LB  # noqa: E402
IDX, IDS = LB.IDX, LB.IDS
HS = (1, 2, 5, 20, 100)


def main():
    teams = sys.argv[1:] or ["7669", "5709", "2152", "3089"]
    acc = {t: collections.defaultdict(list) for t in teams}
    for s in LB.sessions()[:8]:
        px = list(csv.DictReader(open(f"{s}/exchange_prices.csv")))
        X = np.array([[float(r[k]) for k in IDS] for r in px]); ver = [int(r["price_version"]) for r in px]
        row = {v: i for i, v in enumerate(ver)}; ivs = [int(r["interval_id"]) for r in px]
        first = {}
        for i, v in enumerate(ivs): first.setdefault(v, i)
        for t in csv.DictReader(open(f"{s}/trades.csv")):
            if t["team"] not in acc or t["counterparty"] != "exchange":
                continue
            a = acc[t["team"]]; r = row[int(t["price_version"])]; j = IDX[t["product_id"]]
            sg = 1 if t["side"] == "BUY" else -1; q = float(t["quantity"]); p = float(t["price"])
            a["slip/unit"].append((sg * (p - X[r, j]), q))
            a["tick-in-interval"].append((r - first[ivs[r]], q))
            for h in HS:
                if r + h < len(X):
                    a[f"markout {h}"].append((sg * (X[r + h, j] - p), q))
            a["base?"].append((float(j < LB.NB), q))
    for t in teams:
        a = acc[t]
        line = " | ".join(f"{k} {np.average([x for x, _ in v], weights=[q for _, q in v]):+.4f}" for k, v in a.items())
        print(f"{t}: units {sum(q for _, q in a['slip/unit']) / 8:,.0f}/session | " + line)


if __name__ == "__main__":
    main()
