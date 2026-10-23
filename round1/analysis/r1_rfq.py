"""Winning-quote analysis for Round 1. Usage: python round1/analysis/r1_rfq.py [results dir, default round1/results]"""
import csv, sys, os, statistics as st
from collections import defaultdict

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")

def rows(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))

# per product: winning edge per unit vs exchange (ref) and vs fair (B: 2A)
by = defaultdict(list); by_team = defaultdict(list); by_q = defaultdict(list)
gap_all = []; gap_abs_by_iv = defaultdict(list)
arb_turns = defaultdict(int)
for s in sorted(os.listdir(ROOT)):
    if not s.startswith("session_"): continue
    d = os.path.join(ROOT, s)
    px = rows(os.path.join(d, "exchange_prices.csv"))
    for r in px:
        g = float(r["B"]) - 2 * float(r["A"]); gap_all.append(g)
        gap_abs_by_iv[int(r["interval_id"])].append(abs(g))
    pv = {int(r["price_version"]): (float(r["A"]), float(r["B"])) for r in px}
    # customer trades carry reference price and price_version at match
    for r in rows(os.path.join(d, "trades.csv")):
        if r["counterparty"] != "customer": continue
        a, b = pv[int(r["price_version"])]
        prod = r["product_id"]; p = float(r["price"]); ref = float(r["reference_price"])
        fair = 2 * a if prod == "B" else a
        sgn = 1 if r["side"] == "BUY" else -1   # dealer side
        e_ref = -sgn * (p - ref); e_fair = -sgn * (p - fair)
        by[prod].append((e_ref, e_fair)); by_team[r["team"]].append((e_ref, e_fair, prod))
        by_q[int(float(r["quantity"]))].append(e_fair)

for prod, v in sorted(by.items()):
    er = [x[0] for x in v]; ef = [x[1] for x in v]
    print(f"{prod}: n={len(v)} edge vs exch per unit mean {st.mean(er):.3f} med {st.median(er):.3f} | vs fair mean {st.mean(ef):.3f} med {st.median(ef):.3f}")
for q, v in sorted(by_q.items()):
    print(f"qty {q}: n={len(v)} edge vs fair mean {st.mean(v):.3f}")
print("\nper team (n, edge vs exch per unit, edge vs fair per unit, B share)")
for t, v in sorted(by_team.items(), key=lambda x: -len(x[1])):
    print(f"  {t}: n={len(v):4d} ref {st.mean(x[0] for x in v):7.3f} fair {st.mean(x[1] for x in v):7.3f}  B {sum(1 for x in v if x[2]=='B')/len(v):.2f}")
print(f"\nB-2A gap: mean {st.mean(gap_all):.3f} sd {st.pstdev(gap_all):.3f}  mean|gap| {st.mean(abs(g) for g in gap_all):.3f}")
print("mean |gap| by interval:", " ".join(f"{k}:{st.mean(v):.2f}" for k, v in sorted(gap_abs_by_iv.items())))
