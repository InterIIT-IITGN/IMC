"""Who are Round 3's informed customers? Markout of every customer's RFQ side against later fair-value moves."""
import csv, math, sys
from collections import defaultdict, Counter
import numpy as np

D = list(csv.DictReader(open("r3/r3_data.csv")))
P = {k: np.array([float(r[k]) for r in D]) for k in "ABC"}
rounds = np.array([int(r["round"]) for r in D])
R = list(csv.DictReader(open("r3/r3_rfqs.csv")))
print("rows", len(D), "first row of round k:", [int(np.argmax(rounds == k)) for k in (1, 2, 3, 300, 301)])
print("rfqs/interval", Counter(Counter(int(r["interval_id"]) for r in R).values()))
cust = sorted({r["customer_id"] for r in R})
fair = {"A": P["A"], "B": P["B"], "C": P["A"] + P["B"]}   # settlement-formula fair for C
print("\nper customer: n, share by product, size mix, buy share")
for c in cust:
    rr = [r for r in R if r["customer_id"] == c]
    pr = Counter(r["product_id"] for r in rr); sz = Counter(r["quantity"] for r in rr)
    b = sum(r["side"] == "BUY" for r in rr) / len(rr)
    print(c, len(rr), dict(pr), dict(sz), f"buy={b:.2f}")

def mark(c, prod, h, ref_off, series):
    """mean signed move (BUY=+1) h ticks after the reference row of the RFQ's interval, t-stat."""
    xs = []
    for r in R:
        if r["customer_id"] != c or (prod and r["product_id"] != prod): continue
        k = int(r["interval_id"]); i0 = 10 * (k - 1) + ref_off; i1 = i0 + h
        if i1 >= len(D): continue
        p = r["product_id"]; s = 1 if r["side"] == "BUY" else -1
        xs.append(s * (series[p][i1] - series[p][i0]))
    xs = np.array(xs)
    return (xs.mean(), xs.mean() / (xs.std(ddof=1) / math.sqrt(len(xs))), len(xs)) if len(xs) > 2 else (0, 0, 0)

for ref_off in (0, 9):
    print(f"\n=== markout t-stat vs fair, ref row = interval start + {ref_off}; horizons in ticks (10 = 1 interval)")
    hs = (5, 10, 20, 30, 50, 100)
    print("cust  " + "  ".join(f"h={h:>3}" for h in hs))
    for c in cust:
        print(c, "  ".join(f"{mark(c, None, h, ref_off, fair)[1]:+6.1f}" for h in hs))
print("\nmean markout (price units, BUY +) at h=20 ref 0, per customer & product")
for c in cust:
    print(c, "  ".join(f"{p}:{mark(c, p, 20, 0, fair)[0]:+.3f}({mark(c, p, 20, 0, fair)[1]:+.1f})" for p in "ABC"))
