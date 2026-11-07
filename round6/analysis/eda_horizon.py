"""R6 EDA part 3: horizon scan (agreement with return 0:b for b in ticks), per customer, and by size / product tier."""
import numpy as np, pandas as pd, re
from pathlib import Path
R6 = Path(__file__).resolve().parents[2] / "r6"
d = pd.read_csv(R6/"r6_data.csv"); r = pd.read_csv(R6/"r6_rfqs.csv"); rules = pd.read_csv(R6/"r6_settlement_rules.csv")
indep = set(rules['product'][rules.settlement == 'LAST_PRICE'])
prods = [c for c in d.columns if c.startswith('A')]
L = np.log(d[prods].to_numpy()); col = {p: i for i, p in enumerate(prods)}
t = r.interval_id.to_numpy(); j = r.product_id.map(col).to_numpy(); s = np.where(r.side == 'BUY', 1, -1)
base = 10*(t-1)
def agree(a, b, m):
    ia, ib = base + a, base + b; ok = (ib < len(L)) & m
    ret = L[ib[ok], j[ok]] - L[ia[ok], j[ok]]
    return (np.sign(ret) == s[ok]).mean()
cust = sorted(r.customer_id.unique())
bs = [10, 20, 30, 40, 45, 50, 55, 60, 70, 80]
for a in (0, 1, 2):
  print(f"start offset a={a}")
  tab = {c: [round(agree(a, b, (r.customer_id == c).to_numpy()), 4) for b in bs] for c in cust}
  print(pd.DataFrame(tab, index=bs).T.to_string())
# informativeness metric robust to horizon: b where |agree-0.5| summed over informed customers is max
inf = ['UU9Y', 'FR3J', 'CJ2K', 'CE3M', 'TJ3G', 'TN8B', 'AC8U']
for b in range(30, 71, 2):
    print(b, round(sum(abs(agree(0, b, (r.customer_id == c).to_numpy()) - .5) for c in inf), 4), end=" | ")
print()
print("by tier and size (agreement 0:50):")
isind = r.product_id.isin(indep).to_numpy()
rows = []
for c in cust:
    m = (r.customer_id == c).to_numpy()
    rows.append({"cust": c, "indep": round(agree(0, 50, m & isind), 3), "formula": round(agree(0, 50, m & ~isind), 3),
                 "q2": round(agree(0, 50, m & (r.quantity == 2).to_numpy()), 3), "q4": round(agree(0, 50, m & (r.quantity == 4).to_numpy()), 3),
                 "q10": round(agree(0, 50, m & (r.quantity == 10).to_numpy()), 3),
                 "1st half": round(agree(0, 50, m & (t <= 150)), 3), "2nd half": round(agree(0, 50, m & (t > 150)), 3),
                 "buy": round(agree(0, 50, m & (s == 1)), 3), "sell": round(agree(0, 50, m & (s == -1)), 3),
                 "frac_indep": round((m & isind).sum()/m.sum(), 3)})
print(pd.DataFrame(rows).to_string())
print("share of RFQs on independent products", isind.mean())
