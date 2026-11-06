"""Train-only fit of per-(customer, size) impact on base legs (signleg mapping), 20-tick move after interval start.
Prints coefficients (in base tick-sd units per RFQ) for this interval's flow; prior interval flow at a shared ratio."""
import sys, json, numpy as np
sys.path.insert(0, '.')
from round5.sim.kit import load_kit, load_history
K = load_kit('r5'); X, q = load_history('r5')
lo, hi = map(int, (sys.argv[1] if len(sys.argv) > 1 else '0:1800').split(':'))
B = K.base; nb = len(B)
sdb = np.diff(X[0:1800, B], axis=0).std(0)
S = np.sign(K.W)                                       # n x nb
iv, prod, side, qty, cust = q['interval'], q['product'], q['side'], q['qty'], q['customer']
ids = sorted(set(cust)); cid = {c: j for j, c in enumerate(ids)}; sz = {2: 0, 4: 1, 10: 2}
nr = len(ids) * 3
k0, k1 = lo // 10 + 2, (hi - 25) // 10
M = np.zeros((k1 + 2, nb, nr))
for j in range(len(iv)):
    k = iv[j]
    if k < k0 - 1 or k > k1: continue
    M[k, :, cid[cust[j]] * 3 + sz[int(qty[j])]] += side[j] * S[prod[j]]
ys, xs = [], []
for k in range(k0, k1 + 1):
    r0 = (k - 1) * 10
    ys.append((X[r0 + 20, B] - X[r0, B]) / sdb)
    xs.append(np.concatenate([M[k], M[k - 1]], 1))
y = np.concatenate(ys); Z = np.concatenate(xs)
beta, *_ = np.linalg.lstsq(Z, y, rcond=None); res = y - Z @ beta
se = np.sqrt(np.diag(res.var() * np.linalg.inv(Z.T @ Z)))
print('R2 %.4f n %d' % (1 - res.var() / y.var(), len(y)))
out = {}
for c in ids:
    j = cid[c] * 3
    b0 = beta[j:j + 3]; b1 = beta[nr + j:nr + j + 3]
    print('%s now %s (t %s)  prev %s' % (c, np.round(b0, 3), np.round(b0 / se[j:j + 3], 1), np.round(b1, 3)))
    out[c] = [round(float(v), 4) for v in b0]
json.dump(out, open('round5/harsh/flow_coef_%d_%d.json' % (lo, hi), 'w'))
