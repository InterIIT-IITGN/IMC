import csv, math
import numpy as np
D = list(csv.DictReader(open("r3/r3_data.csv")))
P = {k: np.array([float(r[k]) for r in D]) for k in "ABC"}
print("variance ratio VR(h) = var(h-tick change)/(h var(1)), log prices")
for k in "AB":
    x = np.log(P[k]); v1 = np.diff(x).var()
    print(k, " ".join(f"h{h}:{(x[h:]-x[:-h]).var()/(h*v1):.2f}" for h in (2, 5, 10, 20, 50, 100, 200)))
# session-level (10 intervals = 100 ticks) distribution of total move
for k in "AB":
    x = P[k]; m = np.array([x[i+100]-x[i] for i in range(0, len(x)-100, 10)])
    print(k, "100-tick move sd", m.std(), "mean abs", np.abs(m).mean(), "start", x[0], "end", x[-1], "min", x.min(), "max", x.max())
# backward markout: do customers trade WITH the past move?
R = list(csv.DictReader(open("r3/r3_rfqs.csv")))
F = {"A": P["A"], "B": P["B"], "C": P["A"] + P["B"]}
cust = sorted({r["customer_id"] for r in R})
print("\nbackward markout t (side * move over previous h ticks)")
for c in cust:
    out = []
    for h in (10, 30, 100):
        x = []
        for r in R:
            if r["customer_id"] != c: continue
            i1 = 10 * (int(r["interval_id"]) - 1) + 9; i0 = i1 - h
            if i0 < 0: continue
            x.append((1 if r["side"] == "BUY" else -1) * (F[r["product_id"]][i1] - F[r["product_id"]][i0]))
        x = np.array(x); out.append(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))
    print(c, " ".join(f"{v:+5.1f}" for v in out))
# does the ordinary RFQ flow of everyone (net signed units per interval) predict next-interval moves?
net = np.zeros((300, 3)); mv = np.zeros((300, 3))
for r in R:
    j = "ABC".index(r["product_id"]); net[int(r["interval_id"]) - 1, j] += (1 if r["side"] == "BUY" else -1) * float(r["quantity"])
for k in range(300):
    for j, p in enumerate("ABC"):
        mv[k, j] = F[p][min(10 * k + 20, 3000)] - F[p][10 * k + 9]
print("\ncorr(net flow in interval, move over next 2 intervals):", [round(np.corrcoef(net[:, j], mv[:, j])[0, 1], 3) for j in range(3)])
