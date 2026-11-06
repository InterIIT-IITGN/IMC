"""Train-only: compare mappings of a formula RFQ's impact onto its base legs (H-tick move after interval start).
Interval k's flow and interval k-1's flow both included (impact builds over ~20 ticks)."""
import sys, numpy as np
sys.path.insert(0, '.')
from round5.sim.kit import load_kit, load_history
K = load_kit('r5'); X, q = load_history('r5')
lo, hi = (0, 1800) if len(sys.argv) < 2 else map(int, sys.argv[1].split(':'))
B = K.base; nb = len(B)
sdb = np.diff(X[0:1800, B], axis=0).std(0)
W = K.W; sdF = np.sqrt((W ** 2) @ (sdb ** 2))
iv, prod, side, qty, cust = q['interval'], q['product'], q['side'], q['qty'], q['customer']
wt = {'TC8R': 1, 'BL2Y': 1, 'PG1H': 1, 'UD5M': 0.6, 'YK3S': -1, 'VN9G': -1, 'MW1V': -1}
gq = {2: 0.3, 4: 0.6, 10: 1.3}
maps = {
 'covar': lambda i: W[i] * sdb ** 2 / sdF[i],
 'signleg': lambda i: np.sign(W[i]) * sdb,
 'wsd': lambda i: W[i] * sdb,
 'wsd_norm': lambda i: W[i] * sdb / max(1e-9, np.abs(W[i] * sdb).sum()) * sdF[i],
 'w_norm': lambda i: W[i] / np.abs(W[i]).sum() * sdF[i],
 'signleg_norm': lambda i: np.sign(W[i]) * sdb / max(1, (W[i] != 0).sum()) ** 0.5,
}
k0, k1 = lo // 10 + 2, (hi - 25) // 10
for name, f in maps.items():
    Mk = {}
    for j in range(len(iv)):
        k = iv[j]
        if k < k0 - 1 or k > k1: continue
        w = wt.get(cust[j], 0.0) * gq[int(qty[j])] * side[j]
        if w: Mk[k] = Mk.get(k, 0) + w * f(prod[j])
    ys, xs = [], []
    for k in range(k0, k1 + 1):
        r0 = (k - 1) * 10
        y = (X[r0 + 20, B] - X[r0, B]) / sdb       # move after the new flow arrives
        x = Mk.get(k, np.zeros(nb)) / sdb          # this interval's flow, full move ahead
        x2 = Mk.get(k - 1, np.zeros(nb)) / sdb     # last interval's flow, half of its move ahead
        ys.append(y); xs.append(np.stack([x, x2], 1))
    y = np.concatenate(ys); Z = np.concatenate(xs)
    beta, *_ = np.linalg.lstsq(Z, y, rcond=None); res = y - Z @ beta
    cov = res.var() * np.linalg.inv(Z.T @ Z)
    print('%-13s beta %s t %s R2 %.4f' % (name, np.round(beta, 3), np.round(beta / np.sqrt(np.diag(cov)), 1), 1 - res.var() / y.var()))
