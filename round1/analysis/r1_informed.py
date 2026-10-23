"""Do customer trades predict the next price moves? Usage: python round1/analysis/r1_informed.py [results dir, default round1/results]"""
import csv, sys, os, statistics as st
ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
def rows(p):
    with open(p, newline="") as f: return list(csv.DictReader(f))
h = {1: [], 3: [], 10: [], 30: []}
for s in os.listdir(ROOT):
    if not s.startswith("session_"): continue
    d = os.path.join(ROOT, s)
    px = rows(os.path.join(d, "exchange_prices.csv"))
    pv = {int(r["price_version"]): r for r in px}; mx = max(pv)
    for r in rows(os.path.join(d, "rfq.csv")):
        pass
    for r in rows(os.path.join(d, "trades.csv")):
        if r["counterparty"] != "customer": continue
        v = int(r["price_version"]); prod = r["product_id"]
        cs = 1 if r["customer_side"] == "BUY" else -1
        base = float(r["reference_price"])
        for k in h:
            w = min(v + k, mx)
            h[k].append(cs * (float(pv[w][prod]) - base) / (2 if prod == "B" else 1))
for k, v in h.items():
    print(f"+{k:2d} updates: customer-side signed move per unit (A-units) mean {st.mean(v):+.4f}  se {st.pstdev(v)/len(v)**0.5:.4f} n={len(v)}")
