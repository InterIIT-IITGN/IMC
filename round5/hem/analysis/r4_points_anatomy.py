"""Points anatomy of the organisers' R4 table (r4/scoring.csv): ranks per ranking, archetypes, PnL ladder, counterfactuals for 3089.

    python round5/hem/analysis/r4_points_anatomy.py

Checks that the quadratic rule ((N - r) / N)^2 x weight (dense rank, r = 0 for 1st) reproduces the organisers' points exactly.
"""
import csv
from collections import defaultdict

N = 23
W = (("mean_pnl", 1000, "points_pnl"), ("customer_notional", 500, "points_volume"), ("customer_orders", 500, "points_orders"))
rows = list(csv.DictReader(open("r4/scoring.csv")))


def pts(r, w):
    return ((N - r) / N) ** 2 * w


def score(table, team):
    s = 0.0
    for k, (_, w, _) in enumerate(W):
        vals = sorted({v[k] for v in table.values()}, reverse=True)
        s += pts(vals.index(table[team][k]), w)
    return s


for key, w, col in W:
    vals = sorted({float(r[key]) for r in rows}, reverse=True)
    for r in rows:
        r["rk_" + key] = vals.index(float(r[key]))
    err = max(abs(pts(r["rk_" + key], w) - float(r[col])) for r in rows)
    print(f"{key}: quadratic rule max error vs organisers {err:.2f}")


def arche(r):
    if float(r["customer_orders"]) / 100 < 50:
        return "PnL-only"
    return "balanced" if float(r["mean_pnl"]) >= 165000 else "flow-heavy"


print(f"\n{'#':>2} {'team':5} {'archetype':10} {'PnL/s':>7} {'rk':>3} {'ord/s':>6} {'rk':>3} {'notional/s':>10} {'rk':>3} |"
      f" {'pnl':>5} {'vol':>5} {'ord':>5} {'total':>6}")
for r in rows:
    print(f"{r['rank']:>2} {r['team']:5} {arche(r):10} {float(r['mean_pnl'])/1e3:6.0f}k {r['rk_mean_pnl']+1:3} "
          f"{float(r['customer_orders'])/100:6.0f} {r['rk_customer_orders']+1:3} {float(r['customer_notional'])/1e8:9.2f}M "
          f"{r['rk_customer_notional']+1:3} | {float(r['points_pnl']):5.0f} {float(r['points_volume']):5.0f} "
          f"{float(r['points_orders']):5.0f} {float(r['total_points']):6.0f}")
g = defaultdict(list)
for r in rows:
    g[arche(r)].append(r)
print()
for a, rs in g.items():
    m = lambda k: sum(float(r[k]) for r in rs) / len(rs)
    print(f"{a:10} n={len(rs):2}  PnL {m('mean_pnl')/1e3:5.0f}k  pts pnl {m('points_pnl'):4.0f} vol {m('points_volume'):4.0f} "
          f"ord {m('points_orders'):4.0f}  total {m('total_points'):5.0f}  best {max(float(r['total_points']) for r in rs):5.0f}")
pn = sorted((float(r["mean_pnl"]) for r in rows), reverse=True)
print("\nPnL ladder: " + "  ".join(f"{i+1}:{v/1e3:.0f}k={pts(i, 1000):.0f}" for i, v in enumerate(pn[:12])))

base = {r["team"]: [float(r["mean_pnl"]), float(r["customer_notional"]), float(r["customer_orders"])] for r in rows}
print("\nCounterfactuals for 3089 (others unchanged): points, place")
for lab, ch in [("actual", {}), ("PnL 181k (5709's)", {0: 180900}), ("PnL 200k", {0: 200000}), ("PnL 226k (5624's)", {0: 226400}),
                ("PnL 241k (1st)", {0: 240300}), ("PnL 241k, no flow", {0: 240300, 1: 1e6, 2: 100}),
                ("orders 1st", {2: 87700}), ("notional 1st", {1: 1.03e9})]:
    t = {k: list(v) for k, v in base.items()}
    for k, v in ch.items():
        t["3089"][k] = v
    al = {tm: score(t, tm) for tm in t}
    print(f"  {lab:24s} {al['3089']:6.0f}  place {sorted(al.values(), reverse=True).index(al['3089']) + 1}")
