"""IDEAS.md part F: data questions on the R7 history.   python round7/analysis/ideas_f.py

F1 per-customer horizon peak (agreement of side with the move from interval start over 10..80 rows)
F2 RFQ activity and one-sidedness on event products inside the announced window vs the 10 intervals before
F3 size mix by customer type
F4 RFQ count per interval vs the size of the next 4-interval move (a volatility proxy)
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
R7 = ROOT / "r7"
d = pd.read_csv(R7 / "r7_data.csv"); r = pd.read_csv(R7 / "r7_rfqs.csv"); ev = pd.read_csv(R7 / "r7_events.csv")
rules = pd.read_csv(R7 / "r7_settlement_rules.csv")
prods = [c for c in d.columns if c.startswith("K")]
indep = list(rules["product"][rules.settlement == "LAST_PRICE"])
L = np.log(d[prods].to_numpy()); col = {p: i for i, p in enumerate(prods)}
t = r.interval_id.to_numpy(); j = r.product_id.map(col).to_numpy(); s = np.where(r.side == "BUY", 1, -1)
base = 10 * (t - 1)
TYPES = {"VE4H": "smart", "XC0Y": "smart", "YW1W": "smart", "GW3U": "dumb", "VS9Y": "dumb", "GN9K": "dumb"}
pd.set_option("display.width", 220)


def agree(rows, m):
    ok = (base + rows < len(L)) & m
    ret = L[base[ok] + rows, j[ok]] - L[base[ok], j[ok]]
    nz = ret != 0
    return (np.sign(ret[nz]) == s[ok][nz]).mean()


print("## F1 per-customer agreement by horizon (rows; 10 rows = 1 interval)")
grid = list(range(10, 81, 5))
tab = {}
for c in sorted(r.customer_id.unique()):
    m = (r.customer_id == c).to_numpy()
    tab[c] = [round(agree(g, m), 4) for g in grid]
T = pd.DataFrame(tab, index=grid).T
T["type"] = [TYPES.get(c, "neutral") for c in T.index]
T["peak_rows"] = [grid[int(np.argmax(np.abs(np.array(tab[c]) - 0.5)))] for c in T.index]
T["peak_edge"] = [round(float(np.max(np.abs(np.array(tab[c]) - 0.5))), 4) for c in T.index]
print(T.sort_values("type").to_string())
inf = [c for c in TYPES]
fine = {g: round(sum(abs(agree(g, (r.customer_id == c).to_numpy()) - .5) for c in inf), 4) for g in range(30, 51)}
print("pooled informed |agree-0.5| by row 30..50:", fine)

print("\n## F2 RFQs on the event product: announced window vs the 10 intervals before")
rows = []
for _, e in ev.iterrows():
    p = e.product_id
    w = r[(r.product_id == p) & r.interval_id.between(e.first_interval, e.last_interval)]
    pre = r[(r.product_id == p) & r.interval_id.between(e.first_interval - 10, e.first_interval - 1)]
    allp = r[r.interval_id.between(e.first_interval, e.last_interval)]
    before_land = w[w.interval_id < e.interval]
    rows.append({"product": p, "window": f"{e.first_interval}-{e.last_interval}", "landed": int(e.interval), "pct": e.pct,
                 "rfqs_window": len(w), "rfqs_pre10": len(pre),
                 "expected_window": round(len(allp) / len(prods), 1),
                 "buy_share_window": round((w.side == "BUY").mean(), 2) if len(w) else np.nan,
                 "net_side_before_landing": int(np.where(before_land.side == "BUY", 1, -1).sum()),
                 "agrees_with_jump": (np.sign(np.where(before_land.side == "BUY", 1, -1).sum()) == np.sign(e.pct))
                 if len(before_land) else None})
print(pd.DataFrame(rows).to_string(index=False))

print("\n## F3 size mix by customer type (share of RFQs)")
r["type"] = r.customer_id.map(lambda c: TYPES.get(c, "neutral"))
print(pd.crosstab(r.type, r.quantity, normalize="index").round(3).to_string())
print(pd.crosstab(r.customer_id, r.quantity, normalize="index").round(3).assign(type=lambda x: x.index.map(lambda c: TYPES.get(c, "neutral"))).sort_values("type").to_string())
chi = pd.crosstab(r.type, r.quantity)
exp = np.outer(chi.sum(1), chi.sum(0)) / chi.values.sum()
print("chi2 (type x size) =", round(float(((chi.values - exp) ** 2 / exp).sum()), 2), "df =", (chi.shape[0] - 1) * (chi.shape[1] - 1),
      "(5% critical value for df 4: 9.49)")

print("\n## F4 RFQ count per interval vs the next move")
n_int = d["round"].nunique() - 1
cnt = r.groupby("interval_id").size().reindex(range(1, n_int + 1), fill_value=0).to_numpy()
li = L[::10][:, [col[p] for p in indep]]
H = 4
k = np.arange(1, n_int + 1 - H)
mv = np.abs(li[k - 1 + H] - li[k - 1]).mean(1) * 1e4          # mean |4-interval move| of the 50 legs, bps
prev = np.abs(li[k - 1] - li[np.maximum(k - 2, 0)]).mean(1) * 1e4
c = cnt[k - 1]
print(f"corr(count, next 4-interval |move|) = {np.corrcoef(c, mv)[0, 1]:.4f}  (n = {len(k)}, 2 se ~ {2 / np.sqrt(len(k)):.3f})")
print(f"corr(count, previous-interval |move|) = {np.corrcoef(c, prev)[0, 1]:.4f}")
print(f"count: mean {cnt.mean():.1f}, sd {cnt.std():.1f}, min {cnt.min()}, max {cnt.max()}, lag-1 autocorr {np.corrcoef(cnt[:-1], cnt[1:])[0, 1]:.4f}")
q = pd.qcut(c, 4, labels=False)
print("mean next |move| bps by count quartile:", [round(float(mv[q == i].mean()), 2) for i in range(4)])
