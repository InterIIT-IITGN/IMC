"""Round 1 results decomposition. Usage: python round1/analysis/r1_analyze.py [results dir, default round1/results]"""
import csv, sys, os, statistics as st
from collections import defaultdict

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
OURS = "3089"

def rows(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))

tot = {r["team"]: r for r in rows(os.path.join(ROOT, "total_pnl.csv"))}
teams = list(tot)

# per team aggregates
cust_pnl = defaultdict(float); exch_pnl = defaultdict(float); fees = defaultdict(float)
cust_edge = defaultdict(float)          # vs reference price at match
cust_move = defaultdict(float)          # reference -> settlement on customer trades
final_pos = defaultdict(lambda: defaultdict(int))
gap_entry = defaultdict(list)           # B - 2A at entry of exchange trades that build the arb
win_edges = []                          # (team, product, qty, edge vs exchange, edge vs fair)
sess_gap = []
first_arb_iv = defaultdict(list)
exch_qty = defaultdict(float)
n_sess = 0
for s in sorted(os.listdir(ROOT)):
    d = os.path.join(ROOT, s)
    if not s.startswith("session_"): continue
    n_sess += 1
    sv = rows(os.path.join(d, "settlement_value.csv"))
    settle = {}
    for r in sv:
        settle[r["product_id"]] = float(r["settlement_price"])
    px = rows(os.path.join(d, "exchange_prices.csv"))
    pv = {int(r["price_version"]): (float(r["A"]), float(r["B"])) for r in px}
    last = px[-1]
    sess_gap.append(float(last["B"]) - 2 * float(last["A"]))
    tr = rows(os.path.join(d, "trades.csv"))
    seen_first = set()
    for r in tr:
        t = r["team"]; q = float(r["quantity"]); p = float(r["price"]); prod = r["product_id"]
        sgn = 1 if r["side"] == "BUY" else -1
        pnl = sgn * q * (settle[prod] - p) - float(r["fee"])
        fees[t] += float(r["fee"])
        if r["counterparty"] == "exchange":
            exch_pnl[t] += pnl; exch_qty[t] += q
            a, b = pv[int(r["price_version"])]
            if (t, s) not in seen_first:
                seen_first.add((t, s)); first_arb_iv[t].append(int(r["interval_id"]))
            # entry gap: buying B / selling A when B cheap, etc.
            if prod == "B":
                gap_entry[t].append((sgn, b - 2 * a, q))
        else:
            cust_pnl[t] += pnl
            ref = float(r["reference_price"])
            cust_edge[t] += -sgn * q * (p - ref)   # dealer sells (sgn=-1) above ref = positive
            cust_move[t] += sgn * q * (settle[prod] - ref)
    for r in rows(os.path.join(d, "final_pnl.csv")):
        final_pos[r["team"]][(float(r["position_A"]), float(r["position_B"]))] += 1
    # RFQ winners' edges
    for r in rows(os.path.join(d, "rfq.csv")):
        pass

print(f"sessions={n_sess}")
print(f"{'team':>5} {'mean':>7} {'std':>6} {'cust/s':>7} {'exch/s':>7} {'fees/s':>6} {'custN':>5} {'edge/trade':>10} {'move/trade':>10} {'exchQ/s':>7} {'1st iv':>6}  top final pos")
for t in teams:
    T = tot[t]; n = int(T["customer_trades"]) or 1
    fp = sorted(final_pos[t].items(), key=lambda x: -x[1])[:3]
    fiv = st.mean(first_arb_iv[t]) if first_arb_iv[t] else float('nan')
    mark = " <== US" if t == OURS else ""
    print(f"{t:>5} {float(T['mean_pnl']):7.2f} {float(T['std_pnl']):6.2f} {cust_pnl[t]/100:7.2f} {exch_pnl[t]/100:7.2f} {fees[t]/100:6.2f} {T['customer_trades']:>5} {cust_edge[t]/n:10.3f} {cust_move[t]/n:10.3f} {exch_qty[t]/100:7.1f} {fiv:6.2f}  {fp}{mark}")

print("\nfinal B-2A gap per session: mean %.3f sd %.3f" % (st.mean(sess_gap), st.pstdev(sess_gap)))
