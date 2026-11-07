"""R6 EDA part 1: time grid, formula gaps, volatility per product tier."""
import re, numpy as np, pandas as pd
from pathlib import Path
R6 = Path(__file__).resolve().parents[2] / "r6"
d = pd.read_csv(R6/"r6_data.csv"); rules = pd.read_csv(R6/"r6_settlement_rules.csv")
print("round col: unique", d['round'].nunique(), "rows per round", d.groupby('round').size().value_counts().to_dict())
print(d[['time_s','round']].iloc[[0,1,9,10,11,20,3000]])
prods = [c for c in d.columns if c.startswith('A')]
P = d[prods]
form = {}
for _, row in rules.iterrows():
    if row.settlement == 'LAST_PRICE': continue
    terms = {}
    for t in row.settlement.split('+'):
        t = t.strip(); m = re.match(r'(?:([\d.]+)\*)?(A\d+)$', t)
        terms[m.group(2)] = float(m.group(1) or 1)
    form[row['product']] = terms
indep = [p for p in prods if p not in form]
print("independent", len(indep), "formula", len(form))
# depth
depth = {p: 0 for p in indep}
def dep(p):
    if p in depth: return depth[p]
    depth[p] = 1 + max(dep(q) for q in form[p]); return depth[p]
for p in form: dep(p)
print("depth counts", pd.Series({p: depth[p] for p in form}).value_counts().sort_index().to_dict())
# expand formulas to independent weights
def expand(p):
    if p in indep: return {p: 1.0}
    out = {}
    for q, w in form[p].items():
        for r, v in expand(q).items(): out[r] = out.get(r, 0) + w*v
    return out
full = {p: expand(p) for p in form}
# gaps: price - formula on current prices (recursive formula on observed legs, and full expansion)
gap1 = pd.DataFrame({p: P[p] - sum(w*P[q] for q, w in form[p].items()) for p in form})
gapf = pd.DataFrame({p: P[p] - sum(w*P[q] for q, w in full[p].items()) for p in form})
print("gap (direct legs) abs mean / sd, rel bps:")
rel = (gap1 / P[list(form)]) * 1e4
print(rel.abs().mean().describe())
print("example gaps", gap1.iloc[:, :5].describe().T)
# autocorrelation of the gap
ac = [gap1[p].autocorr(1) for p in form]; print("gap lag1 autocorr", np.percentile(ac, [5, 50, 95]))
ac10 = [gap1[p].autocorr(10) for p in form]; print("gap lag10 autocorr", np.percentile(ac10, [5, 50, 95]))
# volatility in bps per tick and per interval (10 ticks)
lr = np.log(P).diff()
vt = lr.std()*1e4
print("indep vol bps/tick", vt[indep].describe().round(2).to_dict())
lr10 = np.log(P.iloc[::10]).diff()
print("indep vol bps/interval", (lr10.std()*1e4)[indep].describe().round(2).to_dict())
# variance ratio
for h in (10, 50, 100, 300):
    vr = (np.log(P[indep]).diff(h).var() / (h*lr[indep].var()))
    print("VR h=%d" % h, vr.describe()[['mean','25%','50%','75%']].round(2).to_dict())
print("price levels indep", P[indep].iloc[0].describe().round(1).to_dict())
# lag-1 autocorrelation of tick returns (mean reversion from tick noise?)
print("tick ret autocorr lag1", np.percentile([lr[p].autocorr(1) for p in indep], [5,50,95]).round(3))
# jumps: big returns in independent products (events?)
z = (lr[indep]/lr[indep].std()).abs()
print("abs z>6 count per product", (z>6).sum().describe().round(2).to_dict())
big = z.stack(); big = big[big > 6].sort_values(ascending=False).head(20); print(big)
