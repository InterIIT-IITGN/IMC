"""Train-only: how formula-product RFQs move the BASE legs. Per interval k and base b, the move of b over
[r0, r0+H] vs predictors built from that interval's RFQs (smart +1, dumb -1, by id)."""
import sys, numpy as np
sys.path.insert(0, '.')
from round5.sim.kit import load_kit, load_history
K = load_kit('r5'); X, q = load_history('r5')
TR = 1800; H = int(sys.argv[1]) if len(sys.argv) > 1 else 20
B = K.base; nb = len(B)
sdb = np.diff(X[:TR, B], axis=0).std(0)
W = K.W                                   # n x nb
sdF = np.sqrt((W ** 2) @ (sdb ** 2))      # implied tick sd of each product
iv, prod, side, qty, cust = q['interval'], q['product'], q['side'], q['qty'], q['customer']
wt = {'TC8R': 1, 'BL2Y': 1, 'PG1H': 1, 'UD5M': 0.6, 'YK3S': -1, 'VN9G': -1, 'MW1V': -1}
gq = {2: 0.3, 4: 0.6, 10: 1.3}
nint = (TR - H) // 10
A = np.zeros((nint, nb)); Bp = np.zeros((nint, nb)); Y = np.zeros((nint, nb)); Self = np.zeros((nint, nb))
for j in range(len(iv)):
    k = iv[j]
    if k > nint: continue
    w = wt.get(cust[j], 0.0) * gq[int(qty[j])] * side[j]
    if not w: continue
    i = prod[j]
    if K.is_base[i]:
        bpos = int(np.nonzero(W[i])[0][0]); Self[k-1, bpos] += w * sdb[bpos]
    else:
        A[k-1] += w * W[i] * sdb ** 2 / sdF[i]
        Bp[k-1] += w * np.sign(W[i]) * sdb
for k in range(1, nint + 1):
    r0 = (k - 1) * 10
    Y[k-1] = X[r0 + H, B] - X[r0, B]
def reg(cols, names):
    Z = np.stack([c.ravel() / sdb.repeat(1) .reshape(1, -1).repeat(nint, 0).ravel() for c in cols], 1)
    y = (Y / sdb).ravel()
    beta, *_ = np.linalg.lstsq(Z, y, rcond=None)
    res = y - Z @ beta; s2 = res.var(); cov = s2 * np.linalg.inv(Z.T @ Z)
    print(names, 'beta', np.round(beta, 3), 't', np.round(beta / np.sqrt(np.diag(cov)), 1), 'R2 %.4f' % (1 - res.var() / y.var()))
reg([Self], ['self'])
reg([A], ['covar'])
reg([Bp], ['signlegs'])
reg([Self, A, Bp], ['self', 'covar', 'signlegs'])
