"""Train-only study (rows 0-1800, intervals 1-180) of how customer RFQs move prices.
For each RFQ at interval k (broadcast at row (k-1)*10), measure the signed move of the product's
price and of its resolved fair from row r0=(k-1)*10 - pre .. r0 + h, in units of the product's tick sd."""
import sys, numpy as np
sys.path.insert(0, '.')
from round5.sim.kit import load_kit, load_history
K = load_kit('r5'); X, q = load_history('r5')
TR = 1800
F = K.fair(X)
sd_tick = np.diff(X[:TR], axis=0).std(0)
iv, prod, side, qty, cust = q['interval'], q['product'], q['side'], q['qty'], q['customer']
r0 = (iv - 1) * 10
ok = (r0 + 60 < TR) & (r0 >= 10)
ids = sorted(set(cust))
print('signed move of product price (tick-sd units) from interval start row, by lag')
lags = [-10, -5, 0, 1, 2, 3, 5, 9, 10, 15, 20, 30, 40, 60]
for c in ids:
    m = ok & (cust == c)
    base = X[r0[m], prod[m]]
    row = []
    for L in lags:
        mv = (X[r0[m] + L, prod[m]] - base) * side[m] / sd_tick[prod[m]]
        row.append(mv.mean())
    t20 = ((X[r0[m] + 20, prod[m]] - base) * side[m] / sd_tick[prod[m]])
    print(c, ' '.join('%+.2f' % v for v in row), ' t20 %.1f n %d' % (t20.mean() / t20.std() * np.sqrt(len(t20)), m.sum()))
print('lags', lags)
