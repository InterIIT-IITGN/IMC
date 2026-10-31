"""R4 analysis of P001-P030 history: vol, drift (variance ratio), EWMA momentum t-stat, correlations, customer-type markouts."""
import csv, numpy as np, collections, sys
rows = list(csv.DictReader(open('r4/r4_data.csv')))
P = [f"P{i:03d}" for i in range(1, 201)]
X = np.array([[float(r[p]) for p in P] for r in rows])
B = X[:, :30]
lr = np.diff(np.log(B), axis=0)
print("ticks", len(X), "base price range", B[0].min(), B[0].max())
sd = lr.std(0)
print("per-tick log sd: min %.5f med %.5f max %.5f" % (sd.min(), np.median(sd), sd.max()))
print("lag-1 autocorr of ticks: mean %.3f" % np.mean([np.corrcoef(lr[1:, i], lr[:-1, i])[0, 1] for i in range(30)]))
# variance ratio at horizon h (non overlapping-ish)
for h in (10, 50, 100, 300):
    vr = []
    for i in range(30):
        c = np.log(B[:, i]); d = c[h:] - c[:-h]
        vr.append(d.var() / (h * lr[:, i].var()))
    print("VR h=%d mean %.2f min %.2f max %.2f" % (h, np.mean(vr), min(vr), max(vr)))
# EWMA momentum predictive t-stat
for hl in (10, 20, 50):
    lam = 0.5 ** (1 / hl); ts = []
    for i in range(30):
        m = 0; sig = []; pred = []
        for t in range(len(lr)):
            if t > 100:
                pred.append(m); sig.append(lr[t, i])
            m = lam * m + (1 - lam) * lr[t, i]
        pred = np.array(pred); sig = np.array(sig)
        ts.append(np.corrcoef(pred, sig)[0, 1] * np.sqrt(len(sig)))
    print("EWMA hl=%d corr t-stat mean %.2f (|t|>2: %d of 30)" % (hl, np.mean(ts), sum(abs(t) > 2 for t in ts)))
# correlation of base returns
C = np.corrcoef(lr.T); off = C[np.triu_indices(30, 1)]
print("cross corr mean %.3f sd %.3f max %.3f" % (off.mean(), off.std(), off.max()))
# drift per base over whole data
tot = np.log(B[-1] / B[0]); print("total log move: mean %.3f sd %.3f" % (tot.mean(), tot.std()), "t-stat sd units", (tot / (sd * np.sqrt(len(lr)))).round(1)[:10])
# formula gap check: P033 = 1.5*P002 etc handled elsewhere
# customer markouts: price move of RFQ product (legs resolved elsewhere) over next k ticks for base products
rf = list(csv.DictReader(open('r4/r4_rfqs.csv')))
types = {"AU3P": "smart", "CJ4N": "dumb", "DQ2W": "dumb", "RT3B": "dumb", "WX2F": "smart", "ZE1K": "smart"}
out = collections.defaultdict(list)
cnt = collections.Counter(); pr = collections.Counter()
for r in rf:
    cnt[r['customer_id']] += 1
    p = r['product_id']; j = P.index(p)
    t0 = (int(r['interval_id']) - 1) * 10
    for h in (10, 50):
        if t0 + h < len(X):
            mv = np.log(X[t0 + h, j] / X[t0, j]) / (sd[j] if j < 30 else 1)
            out[(r['customer_id'], h)].append((1 if r['side'] == 'BUY' else -1) * mv)
print("customer signed markout (t-stat) by horizon (ticks), all products, raw log move/ (base sd only for P001-30)")
for c in sorted(set(cnt)):
    s = []
    for h in (10, 50):
        v = np.array(out[(c, h)]); s.append("h%d t=%.2f" % (h, v.mean() / (v.std() / np.sqrt(len(v)))))
    print(c, types.get(c, "normal"), cnt[c], *s)
