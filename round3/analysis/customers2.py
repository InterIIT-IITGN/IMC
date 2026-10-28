import csv, math
from collections import defaultdict
import numpy as np
D = list(csv.DictReader(open("r3/r3_data.csv")))
P = {k: np.array([float(r[k]) for r in D]) for k in "ABC"}
F = {"A": P["A"], "B": P["B"], "C": P["A"] + P["B"]}
R = list(csv.DictReader(open("r3/r3_rfqs.csv")))
cust = sorted({r["customer_id"] for r in R})
# price process
for k in "AB":
    d = np.diff(np.log(P[k])); print(k, "per-tick log-ret sd", d.std(), "lag1 ac", np.corrcoef(d[:-1], d[1:])[0, 1])
    d10 = np.diff(np.log(P[k])[::10]); print("   per-interval sd", d10.std(), "lag1 ac", np.corrcoef(d10[:-1], d10[1:])[0, 1])
g = P["C"] - P["A"] - P["B"]; print("C gap sd", g.std(), "mean", g.mean(), "lag1 ac", np.corrcoef(g[:-1], g[1:])[0, 1], "min/max", g.min(), g.max())
print("corr dA dB", np.corrcoef(np.diff(P["A"]), np.diff(P["B"]))[0, 1])
# hit rate: P(sign(move)==side) for horizon h ticks, ref = interval start row
def hits(sel, h, ref=0):
    ok = n = 0
    for r in sel:
        k = int(r["interval_id"]); i0 = 10 * (k - 1) + ref; i1 = i0 + h
        if i1 >= len(D): continue
        m = F[r["product_id"]][i1] - F[r["product_id"]][i0]
        if m == 0: continue
        n += 1; ok += (m > 0) == (r["side"] == "BUY")
    return ok, n
print("\nhit rate (n) by customer at h=10,30,100  [binomial z]")
for c in cust:
    row = []
    for h in (10, 30, 100):
        ok, n = hits([r for r in R if r["customer_id"] == c], h); row.append(f"{ok/n:.3f} z={(ok-n/2)/math.sqrt(n/4):+.1f}")
    print(c, "  ".join(row))
print("\nby size (all customers pooled? no: per customer, size 10 only) h=30")
for sz in ("2", "4", "10"):
    row = []
    for c in cust:
        ok, n = hits([r for r in R if r["customer_id"] == c and r["quantity"] == sz], 30); row.append(f"{(ok-n/2)/math.sqrt(n/4):+.1f}")
    print("size", sz, " ".join(row))
print("\nby product, h=30, z per customer")
for p in "ABC":
    row = []
    for c in cust:
        ok, n = hits([r for r in R if r["customer_id"] == c and r["product_id"] == p], 30); row.append(f"{(ok-n/2)/math.sqrt(n/4):+.1f}")
    print(p, " ".join(row))
# interval-level net flow vs forward moves
print("\nregress forward A/B move on per-customer net signed units in the interval (A,B only), h in ticks")
for h in (10, 30, 60):
    for p in "AB":
        X = np.zeros((300, len(cust))); y = np.zeros(300)
        for r in R:
            if r["product_id"] != p: continue
            X[int(r["interval_id"]) - 1, cust.index(r["customer_id"])] += (1 if r["side"] == "BUY" else -1) * float(r["quantity"])
        for k in range(300):
            i0 = 10 * k; i1 = min(i0 + h, len(D) - 1); y[k] = F[p][i1] - F[p][i0]
        A = np.c_[X, np.ones(300)]; beta, *_ = np.linalg.lstsq(A, y, rcond=None)
        res = y - A @ beta; cov = np.linalg.inv(A.T @ A) * res.var(ddof=A.shape[1])
        t = beta[:-1] / np.sqrt(np.diag(cov)[:-1])
        print(f"h={h:3d} {p}", " ".join(f"{x:+.1f}" for x in t))
