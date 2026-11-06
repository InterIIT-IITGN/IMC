"""Round 5 data study (also runs on R4 for comparison): base dynamics, formula gaps, customer markouts.

    python round5/hem/analysis/study.py r5      # or r4
"""
import csv
import sys
from collections import defaultdict

import numpy as np

sys.path.insert(0, 'round5/hem/analysis'); sys.path.insert(0, '.')
from rules import parse_rules, resolve  # noqa: E402

rnd = sys.argv[1] if len(sys.argv) > 1 else 'r5'
bases, rules = parse_rules(f'{rnd}/{rnd}_settlement_rules.csv')
R = resolve(bases, rules)
rows = list(csv.DictReader(open(f'{rnd}/{rnd}_data.csv')))
P = [k for k in rows[0] if k.startswith('P')]
idx = {p: i for i, p in enumerate(P)}
X = np.array([[float(r[p]) for p in P] for r in rows])
nb = len(bases)
B = X[:, :nb]
W = np.zeros((len(P), nb)); c = np.zeros(len(P)); rv = np.zeros(len(P))
for p in P:
    legs, cc, v = R[p]
    for k, w in legs.items():
        W[idx[p], idx[k]] = w
    c[idx[p]] = cc; rv[idx[p]] = v
fair = B @ W.T + c
gap = X - fair
print(f"== {rnd}: {len(P)} products, {nb} bases, {len(rows)} rows")

# --- bases
lr = np.diff(np.log(B), axis=0)
sd = lr.std(0)
vr = {h: np.array([(np.log(B[h:, i]) - np.log(B[:-h, i])).var() / (h * lr[:, i].var()) for i in range(nb)]) for h in (10, 50, 200)}
ac1 = np.array([np.corrcoef(lr[1:, i], lr[:-1, i])[0, 1] for i in range(nb)])
drift_t = lr.mean(0) / (sd / np.sqrt(len(lr)))
C = np.corrcoef(lr.T)[np.triu_indices(nb, 1)]
print(f"base tick log-sd: median {np.median(sd)*100:.3f}%  range {sd.min()*100:.3f}-{sd.max()*100:.3f}%")
print("variance ratio  " + "  ".join(f"h{h}: median {np.median(v):.2f} [{np.percentile(v,10):.2f},{np.percentile(v,90):.2f}]" for h, v in vr.items()))
print(f"lag-1 return autocorr median {np.median(ac1):.3f}  |drift t| > 2: {(abs(drift_t) > 2).sum()}/{nb}  cross-corr mean {C.mean():.3f} sd {C.std():.3f} max|{abs(C).max():.3f}|")
# EWMA momentum predictive t-stat (pooled): sign of ewma(20) predicts next 20 ticks
H = 20
lam = 0.5 ** (1 / 20)
m = np.zeros(nb); preds = []
for t in range(1, len(lr) - H):
    m = lam * m + (1 - lam) * lr[t - 1]
    if t > 60 and t % 5 == 0:
        fut = np.log(B[t + H] / B[t])
        preds.append(np.sign(m) * fut / (sd * np.sqrt(H)))
preds = np.array(preds).ravel()
print(f"EWMA-20 momentum -> next {H}: mean z {preds.mean():+.4f}  t {preds.mean()/preds.std()*np.sqrt(len(preds)/ (H/5)):+.2f} (overlap-adj)")

# --- formula gaps
F = [idx[p] for p in rules]
g = gap[:, F]
phi = np.array([np.corrcoef(g[1:, j], g[:-1, j])[0, 1] for j in range(len(F))])
gsd = g.std(0)
fsd = np.diff(fair[:, F], axis=0).std(0)  # per-tick fair move sd
fee = None
try:
    mod = __import__(f'{rnd}.{rnd}_exchange', fromlist=['PRODUCT_SPECS'])
    S = mod.PRODUCT_SPECS
    fee = np.array([S[P[j]]['fee_per_unit'] for j in F])
    lim = np.array([S[P[j]]['interval_max_long'] for j in F])
    elim = np.array([S[P[j]]['max_long'] for j in F])
    pen = np.array([S[P[j]]['breach_penalty_per_unit'] for j in F])
except Exception as e:
    print("specs", e)
print(f"gap sd: median {np.median(gsd):.3f}  [10%,90%] {np.percentile(gsd,10):.3f},{np.percentile(gsd,90):.3f}; gap/fee median {np.median(gsd/fee):.1f}")
print(f"gap AR1 phi: median {np.median(phi):.3f} [10%,90%] {np.percentile(phi,10):.3f},{np.percentile(phi,90):.3f}; half-life median {np.median(np.log(.5)/np.log(np.clip(phi,1e-3,.9999))):.1f} ticks")
print(f"gap mean/sd |median| {np.median(abs(g.mean(0))/gsd):.2f}; rand sd median {np.median(np.sqrt(rv[F])):.2f}; fair tick sd median {np.median(fsd):.3f}")
print(f"formula limits during: {dict(zip(*np.unique(lim, return_counts=True)))}  end: {dict(zip(*np.unique(elim, return_counts=True)))}")
print(f"fees: {dict(zip(*np.unique(fee, return_counts=True)))}  penalty median {np.median(pen):.2f} max {pen.max():.2f}")
# Gap-capture proxy: per product sum over ticks of |dgap| beyond 2*fee, * interval limit -> rough upper bound
cap = np.clip(np.abs(np.diff(g, axis=0)) - 2 * fee, 0, None).sum(0) * lim / (len(rows) / 10)
print(f"rough gap-churn bound per interval (sum |dgap|-2fee)*limit: total {cap.sum():.0f}, top-20 share {np.sort(cap)[-20:].sum()/cap.sum():.2f}")
# does the gap predict the exchange price move or the fair move? regress dP and dFair on -gap
dP = np.diff(X[:, F], axis=0); dF = np.diff(fair[:, F], axis=0)
bp = np.sum(dP * -g[:-1]) / np.sum(g[:-1] ** 2); bf = np.sum(dF * -g[:-1]) / np.sum(g[:-1] ** 2)
print(f"gap closes via exchange price {bp:.3f}/tick vs via fair {bf:.3f}/tick")

# --- customers
rf = list(csv.DictReader(open(f'{rnd}/{rnd}_rfqs.csv')))
nper = len(rf) / int(rf[-1]['interval_id'])
print(f"RFQs: {len(rf)}  per interval {nper:.0f}  base-product share {np.mean([idx[r['product_id']] < nb for r in rf]):.2f}")
mk = defaultdict(lambda: defaultdict(list))
for r in rf:
    t0 = (int(r['interval_id']) - 1) * 10
    j = idx[r['product_id']]; s = 1 if r['side'] == 'BUY' else -1
    base_sd = np.diff(fair[:, j]).std()
    for h in (1, 10, 30, 100):
        if t0 + h < len(X):
            mk[r['customer_id']][h].append(s * (fair[t0 + h, j] - fair[t0, j]) / (base_sd * np.sqrt(h)))
    mk[r['customer_id']]['buy'].append(s > 0)
    mk[r['customer_id']]['base'].append(j < nb)
    mk[r['customer_id']]['q'].append(int(r['quantity']))
types = {}
try:
    types = __import__(f'{rnd}.{rnd}_participant', fromlist=['x']).__dict__.get('CUSTOMER_TYPES', {})
except Exception:
    pass
print("customer  n    buy%  base%  mean q   z(h=1)  z(h=10)  z(h=30)  z(h=100)  (z = mean markout in sd units * sqrt(n), customer's direction)")
for cid in sorted(mk, key=lambda k: -np.mean(mk[k][30])):
    d = mk[cid]
    zs = [np.mean(d[h]) * np.sqrt(len(d[h])) for h in (1, 10, 30, 100)]
    print(f"{cid}  {len(d['buy']):5d} {np.mean(d['buy'])*100:5.1f} {np.mean(d['base'])*100:5.1f}  {np.mean(d['q']):5.2f}  " + "  ".join(f"{z:+7.2f}" for z in zs) + f"   {types.get(cid, '')}")
