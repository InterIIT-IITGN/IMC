"""R6 EDA part 6: tick return shape, cross-correlation of independent products, RFQ product mix and notional, side balance."""
import numpy as np, pandas as pd, re
from pathlib import Path
R6 = Path(__file__).resolve().parents[2] / "r6"
d = pd.read_csv(R6/"r6_data.csv"); r = pd.read_csv(R6/"r6_rfqs.csv"); rules = pd.read_csv(R6/"r6_settlement_rules.csv")
prods = [c for c in d.columns if c.startswith('A')]
indep = list(rules['product'][rules.settlement == 'LAST_PRICE'])
lr = np.log(d[prods]).diff().dropna()
print("kurtosis tick returns indep (normal=0):", lr[indep].kurt().describe()[['mean','min','max']].round(2).to_dict())
lr10 = np.log(d[prods].iloc[::10]).diff().dropna()
c = lr10[indep].corr().to_numpy(); off = c[~np.eye(50, dtype=bool)]
print("indep interval-return corr: mean %.3f sd %.3f max %.3f (null sd %.3f)" % (off.mean(), off.std(), off.max(), 1/np.sqrt(300)))
print("tick vol stability: first vs second half corr", round(np.corrcoef(lr[indep].iloc[:1500].std(), lr[indep].iloc[1500:].std())[0, 1], 3))
print("vol ratio 2nd/1st half", (lr[indep].iloc[1500:].std()/lr[indep].iloc[:1500].std()).describe()[['mean','min','max']].round(3).to_dict())
# intraday: interval-boundary jumps vs within? tick return variance by position within interval
pos = (np.arange(len(lr)) + 1) % 10
print("variance by row-in-interval (indep, x1e8):", [round((lr[indep].to_numpy()[pos == k]**2).mean()*1e8, 1) for k in range(10)])
# rfq mix
px = d[prods].iloc[0]
r['notional'] = r.quantity * r.product_id.map(px)
print("RFQ notional mean %.0f median %.0f; by tier indep %.0f formula %.0f" % (r.notional.mean(), r.notional.median(),
      r.notional[r.product_id.isin(indep)].mean(), r.notional[~r.product_id.isin(indep)].mean()))
print("price level formula products", px[[p for p in prods if p not in indep]].describe().round(0).to_dict())
print("rfqs per interval histogram (deciles):", np.percentile(r.groupby('interval_id').size(), np.arange(0, 101, 10)).round(0))
print("customer share by interval correlated with count?", r.groupby('interval_id').customer_id.nunique().describe()[['min','mean']].to_dict())
# side persistence: within customer x product, consecutive sides
r = r.sort_values(['customer_id', 'product_id', 'interval_id'])
same = (r.groupby(['customer_id', 'product_id']).side.shift() == r.side)
gap = r.interval_id - r.groupby(['customer_id', 'product_id']).interval_id.shift()
print("P(same side as previous RFQ same cust+product) within 5 intervals:", round(same[gap <= 5].mean(), 3), "n", (gap <= 5).sum())
