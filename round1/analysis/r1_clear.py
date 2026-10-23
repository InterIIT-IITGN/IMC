"""Distribution of R1 clearing edge (winning price vs exchange mid, per unit, + = dealer-favourable)."""
import csv, sys, os, statistics as st
ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
def rows(p):
    with open(p, newline="") as f: return list(csv.DictReader(f))
E = {}
for s in os.listdir(ROOT):
    if not s.startswith("session_"): continue
    for r in rows(os.path.join(ROOT, s, "trades.csv")):
        if r["counterparty"] != "customer": continue
        sgn = 1 if r["side"] == "BUY" else -1
        e = -sgn * (float(r["price"]) - float(r["reference_price"]))
        E.setdefault((r["product_id"], int(float(r["quantity"]))), []).append(e)
for k in sorted(E):
    v = sorted(E[k]); n = len(v)
    print(k, f"n={n} mean {st.mean(v):+.3f} sd {st.pstdev(v):.3f} p10 {v[n//10]:+.3f} p50 {v[n//2]:+.3f} p90 {v[9*n//10]:+.3f}")
