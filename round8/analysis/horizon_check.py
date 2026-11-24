"""R8 customer horizon and accuracy by data half (rows 0.5 s, 10 per interval).

    python round8/analysis/horizon_check.py [--round r8]

Agreement = sign(side) == sign(log price of own product at interval start + h rows minus at interval start).
Prints the informed-customer |agreement - 0.5| sum per horizon in rows, for the training half (intervals 1-150),
the held-out half (151-300) and all, plus the per-customer accuracy at the best horizon on the TRAINING half only.
"""
import argparse, re
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser(); ap.add_argument("--round", default="r8"); a = ap.parse_args()
rn = a.round
d = pd.read_csv(ROOT / rn / f"{rn}_data.csv"); r = pd.read_csv(ROOT / rn / f"{rn}_rfqs.csv")
prods = [c for c in d.columns if re.fullmatch(r"[A-Z]\d{3}", c)]
L = np.log(d[prods].to_numpy()); col = {p: i for i, p in enumerate(prods)}
pi = r.product_id.map(col).to_numpy(); it = r.interval_id.to_numpy(); sd = np.where(r.side == "BUY", 1, -1)
row0 = 10 * (it - 1)
print("interval ids", it.min(), it.max(), "rows", len(d))
custs = sorted(r.customer_id.unique())


def agree(h, mask):
    ok = mask & (row0 + h < len(d))
    mv = L[row0[ok] + h, pi[ok]] - L[row0[ok], pi[ok]]
    g = (np.sign(mv) == sd[ok]) & (mv != 0)
    c = r.customer_id.to_numpy()[ok]
    return pd.Series(g).groupby(c).mean(), pd.Series(g).groupby(c).size()


halves = {"train": it <= 150, "holdout": it > 150, "all": it > 0}
hs = list(range(5, 121, 5))
res = {}
for name, m in halves.items():
    rows = []
    for h in hs:
        s, n = agree(h, m)
        rows.append(s)
    res[name] = pd.DataFrame(rows, index=hs)
# informed set chosen on train half at h=60 rows (|z|>3)
tr60 = res["train"].loc[60]
ntr = agree(60, halves["train"])[1]
z = (tr60 - 0.5) / np.sqrt(0.25 / ntr)
inf = list(z[abs(z) > 3].index)
print("informed on train half (|z|>3 at 60 rows):", inf)
for name in halves:
    dev = (res[name][inf] - 0.5).abs().sum(axis=1)
    print(f"{name:8s} peak rows {dev.idxmax()}:", " ".join(f"{h}:{v:.3f}" for h, v in dev.items()))
for name in halves:
    print(f"\n{name}: accuracy by customer at 40/50/60/70 rows")
    print(res[name].loc[[40, 50, 60, 70]].T.round(3).to_string())
