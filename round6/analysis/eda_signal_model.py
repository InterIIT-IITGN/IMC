"""R6 EDA part 4: signal model. Agreement vs |5-interval return| (sign model => flat), and whether an RFQ on a
formula product informs its legs (projected) as much as the product itself."""
import numpy as np, pandas as pd, re
from pathlib import Path
R6 = Path(__file__).resolve().parents[2] / "r6"
d = pd.read_csv(R6/"r6_data.csv"); r = pd.read_csv(R6/"r6_rfqs.csv"); rules = pd.read_csv(R6/"r6_settlement_rules.csv")
prods = [c for c in d.columns if c.startswith('A')]
L = np.log(d[prods].to_numpy()); col = {p: i for i, p in enumerate(prods)}
t = r.interval_id.to_numpy(); j = r.product_id.map(col).to_numpy(); s = np.where(r.side == 'BUY', 1, -1)
base = 10*(t-1); ok = base + 50 < len(L)
ret = np.full(len(r), np.nan); ret[ok] = L[base[ok]+50, j[ok]] - L[base[ok], j[ok]]
X = {'UU9Y': .56, 'FR3J': .556, 'CJ2K': .537, 'CE3M': .434, 'TJ3G': .435, 'TN8B': .452}
r['ret'] = ret; r['s'] = s
for grp, cs in [('smart', ['UU9Y','FR3J','CJ2K']), ('dumb', ['CE3M','TJ3G','TN8B']), ('neutral', ['AC8U','QH3B','SV6O','VZ2N','WC8J','ZB2X'])]:
    m = r.customer_id.isin(cs) & ok
    sub = r[m].copy(); sub['q'] = pd.qcut(sub.ret.abs(), 5, labels=False)
    g = sub.groupby('q').apply(lambda x: pd.Series({'absret_bps': x.ret.abs().mean()*1e4, 'agree': (np.sign(x.ret) == x.s).mean(), 'n': len(x)}))
    print(grp); print(g.round(3).to_string())
    print('  mean s*ret bps', round((sub.s*sub.ret).mean()*1e4, 2), ' mean |ret| bps', round(sub.ret.abs().mean()*1e4, 1))
# Is the information about the product (incl. its own gap) or about its legs? compare agreement with product return
# vs with formula-of-legs return for formula RFQs.
form = {}
for _, row in rules.iterrows():
    if row.settlement == 'LAST_PRICE': continue
    form[row['product']] = {m.group(2): float(m.group(1) or 1) for m in (re.match(r'(?:([\d.]+)\*)?(A\d+)$', x.strip()) for x in row.settlement.split('+'))}
P = d[prods].to_numpy()
fl = np.zeros(len(r)) * np.nan
for k in np.where(ok & r.product_id.isin(form).to_numpy())[0]:
    p = r.product_id.iat[k]; b = base[k]
    v0 = sum(w*P[b, col[q]] for q, w in form[p].items()); v1 = sum(w*P[b+50, col[q]] for q, w in form[p].items())
    fl[k] = np.log(v1/v0)
r['fret'] = fl
for c in X:
    m = (r.customer_id == c) & r.fret.notna()
    print(c, 'agree own', round((np.sign(r.ret[m]) == r.s[m]).mean(), 4), 'agree legs-formula', round((np.sign(r.fret[m]) == r.s[m]).mean(), 4))
# product vol by tier, 5-interval
lr5 = pd.DataFrame(L[50:] - L[:-50], columns=prods)
print('5-interval |ret| bps: indep', round(lr5[[p for p in prods if p not in form]].abs().mean().mean()*1e4, 1), 'formula', round(lr5[list(form)].abs().mean().mean()*1e4, 1))
