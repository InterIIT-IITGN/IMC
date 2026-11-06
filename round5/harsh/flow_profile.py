"""Impact profile: coefficient of interval-k flow (signleg, prior weights) on the base move from r0 to r0+H, H=1..80.
Controls for flows of other intervals by including k-3..k+3 flows as separate regressors."""
import sys, numpy as np
sys.path.insert(0, '.')
from round5.sim.kit import load_kit, load_history
K = load_kit('r5'); X, q = load_history('r5')
lo, hi = map(int, (sys.argv[1] if len(sys.argv) > 1 else '0:1800').split(':'))
B = K.base; nb = len(B)
sdb = np.diff(X[0:1800, B], axis=0).std(0)
S = np.sign(K.W)
wt = {'TC8R': 1, 'BL2Y': 1, 'PG1H': 1, 'YK3S': -1, 'VN9G': -1, 'MW1V': -1}
gq = {2: 0.05, 4: 0.17, 10: 0.35}
iv, prod, side, qty, cust = q['interval'], q['product'], q['side'], q['qty'], q['customer']
nk = 301
M = np.zeros((nk + 10, nb))
for j in range(len(iv)):
    w = wt.get(cust[j], 0) * gq[int(qty[j])] * side[j]
    if w: M[iv[j]] += w * S[prod[j]]
k0, k1 = lo // 10 + 5, (hi - 90) // 10
for H in (5, 10, 15, 20, 25, 30, 40, 50, 60, 80):
    ys, xs = [], []
    for k in range(k0, k1 + 1):
        r0 = (k - 1) * 10
        ys.append((X[r0 + H, B] - X[r0, B]) / sdb)
        xs.append(np.stack([M[k + d] for d in range(-3, 9)], 1))
    y = np.concatenate(ys); Z = np.concatenate(xs)
    beta, *_ = np.linalg.lstsq(Z, y, rcond=None); res = y - Z @ beta
    se = np.sqrt(np.diag(res.var() * np.linalg.inv(Z.T @ Z)))
    print('H %2d  k-3..k-1 %s | k %.2f (t %.1f) | k+1.. %s' % (H, np.round(beta[:3], 2), beta[3], beta[3] / se[3], np.round(beta[4:9], 2)))
