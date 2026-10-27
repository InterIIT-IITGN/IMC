import csv, math
import numpy as np
D = list(csv.DictReader(open("r3/r3_data.csv")))
P = {k: np.array([float(r[k]) for r in D]) for k in "ABC"}
F = {"A": P["A"], "B": P["B"], "C": P["A"] + P["B"]}
R = list(csv.DictReader(open("r3/r3_rfqs.csv")))
cust = sorted({r["customer_id"] for r in R})
# z-score of the normalised markout: sum(side * move/sd_h) over RFQs, per customer, scanning h
sd = {}
def mv(r, h):
    k = int(r["interval_id"]); i0 = 10 * (k - 1) + 9; i1 = i0 + h      # i0 = last tick before the match
    if i1 >= len(D): return None
    p = r["product_id"]; return (1 if r["side"] == "BUY" else -1) * (F[p][i1] - F[p][i0])
hs = [2, 5, 10, 15, 20, 30, 40, 60, 80, 100, 150, 200]
print("t-stat of mean signed move by horizon (ticks, ref=last tick before match)")
print("cust  " + " ".join(f"{h:>5}" for h in hs))
rows = {}
for c in cust:
    out = []
    for h in hs:
        x = [mv(r, h) for r in R if r["customer_id"] == c]; x = np.array([v for v in x if v is not None])
        out.append(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))
    rows[c] = out; print(f"{c} " + " ".join(f"{v:+5.1f}" for v in out))
top = ["FK5S", "H3VN", "MR8Y"]
print("\npooled top-3 and the rest")
for name, grp in (("top3", top), ("rest", [c for c in cust if c not in top])):
    out = []
    for h in hs:
        x = np.array([v for r in R if r["customer_id"] in grp for v in [mv(r, h)] if v is not None])
        out.append(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))
    print(f"{name:5s} " + " ".join(f"{v:+5.1f}" for v in out))
# split-half stability for the top customers: first 150 vs last 150 intervals at h=60
print("\nsplit halves (h=60): mean signed move per RFQ, first 150 / last 150 intervals")
for c in cust:
    a = np.array([v for r in R if r["customer_id"] == c and int(r["interval_id"]) <= 150 for v in [mv(r, 60)] if v is not None])
    b = np.array([v for r in R if r["customer_id"] == c and int(r["interval_id"]) > 150 for v in [mv(r, 60)] if v is not None])
    print(c, f"{a.mean():+.3f} {b.mean():+.3f}")
