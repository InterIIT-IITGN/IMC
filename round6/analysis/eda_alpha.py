"""R6 EDA part 5: aggregated customer signal -> predicted return of every product, and its realised predictive power.
Signal of an RFQ (customer c, side s, product p, interval tau): E[r_p over 5 intervals] = s*(2x_c-1)*sqrt(2/pi)*sigma_p5.
Projected onto independent leg i: beta_{p,i} sigma_i^2 / sigma_p^2 (Gaussian projection, independent legs).
At the start of interval t the remaining expected move from an RFQ of interval tau is (tau+5-t)/5 of it (t in tau..tau+4)."""
import numpy as np, pandas as pd, re, sys
from pathlib import Path
R6 = Path(__file__).resolve().parents[2] / "r6"
d = pd.read_csv(R6/"r6_data.csv"); r = pd.read_csv(R6/"r6_rfqs.csv"); rules = pd.read_csv(R6/"r6_settlement_rules.csv")
prods = [c for c in d.columns if c.startswith('A')]; col = {p: i for i, p in enumerate(prods)}
P = d[prods].to_numpy(); L = np.log(P)
form = {}
for _, row in rules.iterrows():
    if row.settlement != 'LAST_PRICE':
        form[row['product']] = {m.group(2): float(m.group(1) or 1) for m in (re.match(r'(?:([\d.]+)\*)?(A\d+)$', x.strip()) for x in row.settlement.split('+'))}
indep = [p for p in prods if p not in form]; ii = {p: k for k, p in enumerate(indep)}
def expand(p):
    if p not in form: return {p: 1.0}
    out = {}
    for q, w in form[p].items():
        for z, v in expand(q).items(): out[z] = out.get(z, 0) + w*v
    return out
W = np.zeros((300, 50))
for p in prods:
    for q, w in expand(p).items(): W[col[p], ii[q]] = w
sig_i = (L[10::10, [col[p] for p in indep]] - L[:-10:10, [col[p] for p in indep]]).std(0)  # per-interval log vol, indep
X = dict(UU9Y=.56, FR3J=.556, CJ2K=.537, CE3M=.434, TJ3G=.435, TN8B=.452, AC8U=.51, QH3B=.508, VZ2N=.51, SV6O=.495, WC8J=.498, ZB2X=.497)
if len(sys.argv) > 1 and sys.argv[1] == 'informed_only':
    X = {k: v for k, v in X.items() if abs(v-.5) > .02}
T = 300
# beta per interval start (use row 10(t-1) prices)
pred = np.zeros((T+6, 50))   # expected remaining log return of indep i at start of interval t (index t)
proj_cache = {}
for row in r.itertuples():
    x = X.get(row.customer_id); 
    if x is None: continue
    t0 = row.interval_id; b = 10*(t0-1); p = col[row.product_id]
    w = W[p]; beta = w * P[b, [col[q] for q in indep]] / P[b, p]          # dlogP_p / dlogP_i
    var_p = (beta**2 * sig_i**2).sum()
    er_p5 = (1 if row.side == 'BUY' else -1) * (2*x-1) * np.sqrt(2/np.pi) * np.sqrt(5*var_p)
    proj = beta * sig_i**2 / var_p * er_p5     # E[r_i over 5 intervals | this RFQ]
    for k in range(5):
        pred[t0+k] += proj/5     # its expected contribution to interval t0+k
# realised per-interval returns of indep products: interval t = rows 10(t-1) -> 10t
real = np.full((T+6, 50), np.nan)
for t in range(1, T+1):
    real[t] = L[10*t, [col[p] for p in indep]] - L[10*(t-1), [col[p] for p in indep]]
m = ~np.isnan(real[1:T+1]).any(1)
pr, rl = pred[1:T+1][m].ravel(), real[1:T+1][m].ravel()
print("corr(pred, realised) per interval, pooled:", round(np.corrcoef(pr, rl)[0, 1], 4))
print("regression slope realised on pred:", round(np.polyfit(pr, rl, 1)[0], 3))
print("pred sd bps/interval:", round(pr.std()*1e4, 2), " realised sd:", round(rl.std()*1e4, 1))
# by halves
for h, sl in (('first half', slice(1, 151)), ('second half', slice(151, T+1))):
    a, b = pred[sl].ravel(), real[sl].ravel(); k = ~np.isnan(b)
    print(h, round(np.corrcoef(a[k], b[k])[0, 1], 4))
# toy PnL: hold q_i = clip(c * pred_i / sigma_i^2, +-Q) each interval (no costs), in currency
prices = P[::10][:T+1][:, [col[p] for p in indep]]
for Q in (50, 100):
    pos = np.clip(pred[1:T+1] / (sig_i**2) * 2000, -Q, Q)
    gross = (pos * (prices[1:T+1] - prices[:T])).sum()
    turn = np.abs(np.diff(np.vstack([np.zeros(50), pos]), axis=0))
    print(f"Q={Q}: gross PnL over 300 intervals {gross:.0f}; turnover units {turn.sum():.0f}; mean |pos| {np.abs(pos).mean():.1f}")
np.save(Path(__file__).with_name('pred_indep.npy'), pred)
