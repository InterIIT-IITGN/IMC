"""Exchange-arb execution per team in Round 1. Usage: python round1/analysis/r1_arb.py [results dir, default round1/results]"""
import csv, sys, os, statistics as st
from collections import defaultdict

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")

def rows(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))

tot = {r["team"]: r for r in rows(os.path.join(ROOT, "total_pnl.csv"))}
capt = defaultdict(float); bq = defaultdict(float); flips = defaultdict(int); trades_n = defaultdict(int)
entry_abs = defaultdict(list); first_pv = defaultdict(list); end_pos_gap = defaultdict(list)
pnl_sess = defaultdict(dict); gapsess = {}
for s in sorted(os.listdir(ROOT)):
    if not s.startswith("session_"): continue
    d = os.path.join(ROOT, s)
    px = rows(os.path.join(d, "exchange_prices.csv"))
    pv = {int(r["price_version"]): float(r["B"]) - 2 * float(r["A"]) for r in px}
    gapsess[s] = [pv[k] for k in sorted(pv)]
    posB = defaultdict(float)
    for r in rows(os.path.join(d, "trades.csv")):
        if r["counterparty"] != "exchange" or r["product_id"] != "B": continue
        t = r["team"]; q = float(r["quantity"]); sgn = 1 if r["side"] == "BUY" else -1
        g = pv[int(r["price_version"])]
        capt[t] += sgn * q * (-g)         # buying B when gap<0 captures |gap|
        bq[t] += q; trades_n[t] += 1
        if posB[t] == 0: first_pv[t].append(int(r["price_version"]))
        new = posB[t] + sgn * q
        if posB[t] * new < 0 or (posB[t] != 0 and new == 0): flips[t] += 1
        if abs(new) > abs(posB[t]): entry_abs[t].append(abs(g))
        posB[t] = new
    for r in rows(os.path.join(d, "final_pnl.csv")):
        pnl_sess[r["team"]][s] = float(r["pnl"])

print(f"{'team':>5} {'mean':>6} {'gapCapt/s':>9} {'Bqty/s':>7} {'flips/s':>7} {'entry|g|':>8} {'firstPV':>7}")
for t in tot:
    if not bq[t]: continue
    print(f"{t:>5} {float(tot[t]['mean_pnl']):6.2f} {capt[t]/100:9.2f} {bq[t]/100:7.1f} {flips[t]/100:7.2f} {st.mean(entry_abs[t]):8.3f} {st.median(first_pv[t]):7.0f}")

# gap autocorrelation / half-life
import math
xs = []; ys = []
for g in gapsess.values():
    xs += g[:-1]; ys += g[1:]
mx, my = st.mean(xs), st.mean(ys)
phi = sum((x-mx)*(y-my) for x, y in zip(xs, ys)) / sum((x-mx)**2 for x in xs)
print(f"\ngap AR(1) per 0.5s update phi={phi:.3f} half-life {math.log(0.5)/math.log(phi):.1f} updates")
# correlation of team PnL with ours per session
ours = pnl_sess["3089"]
for t in ["4389", "4860", "2477"]:
    d = [pnl_sess[t][s] - ours[s] for s in ours]
    print(f"{t} - 3089 per session: mean {st.mean(d):.2f} se {st.pstdev(d)/10:.2f}")
