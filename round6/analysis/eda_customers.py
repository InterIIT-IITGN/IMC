"""R6 EDA part 2: customer accuracy x and the horizon. For each RFQ in interval t (rows 10(t-1)..),
agreement of its side with the log return of its own product from row a to row b."""
import numpy as np, pandas as pd
from pathlib import Path
R6 = Path(__file__).resolve().parents[2] / "r6"
d = pd.read_csv(R6/"r6_data.csv"); r = pd.read_csv(R6/"r6_rfqs.csv")
prods = [c for c in d.columns if c.startswith('A')]
L = np.log(d[prods].to_numpy()); col = {p: i for i, p in enumerate(prods)}
t = r.interval_id.to_numpy(); j = r.product_id.map(col).to_numpy(); s = np.where(r.side == 'BUY', 1, -1)
base = 10*(t-1)
def agree(a, b, mask=None):
    ia, ib = base + a, base + b; ok = (ib < len(L)) & (ia >= 0)
    if mask is not None: ok &= mask
    ret = L[ib[ok], j[ok]] - L[ia[ok], j[ok]]
    nz = ret != 0
    return (np.sign(ret[nz]) == s[ok][nz]).mean(), (s[ok]*ret).mean()*1e4, ok.sum()
print("all customers: agreement of side with return from row a to row b (relative to interval start)")
for a, b in [(-10,0),(0,1),(0,5),(0,10),(10,20),(20,30),(30,40),(40,50),(0,20),(0,30),(0,40),(0,50),(0,100)]:
    print(a, b, "agree %.4f  mean signed ret bps %.2f n %d" % agree(a, b))
print()
cust = sorted(r.customer_id.unique())
rows = []
for c in cust:
    m = (r.customer_id == c).to_numpy()
    row = {"cust": c, "n": m.sum()}
    for a, b in [(-10,0),(0,10),(10,20),(20,30),(30,40),(40,50),(50,60),(0,30),(0,50)]:
        row[f"{a}:{b}"] = round(agree(a, b, m)[0], 3)
    row["ret0:30bps"] = round(agree(0, 30, m)[1], 1)
    rows.append(row)
print(pd.DataFrame(rows).to_string())
