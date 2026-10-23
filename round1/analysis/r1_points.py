"""Round 1 competition points, using the scoring mechanism of the problem statement.

points = ((N - r) / N)^2 x weight; weights P (net PnL), P/2 (customer volume), P/2 (customer orders), P = 100.
PnL: teams with positive average PnL, ranked by it. Volume / orders: the same teams with >= 1 customer trade,
ranked by customer notional / number of RFQs filled. Dense ranking; ties share the points of the ranks they occupy.
Usage: python round1/analysis/r1_points.py [results dir, default round1/results]
"""
import csv, os, sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
P = 100.0

def dense_points(values, n, weight):
    """values: {team: score}, higher is better. Dense ranking, tied teams split the points of their ranks."""
    order = sorted(set(values.values()), reverse=True)
    rank = {v: i + 1 for i, v in enumerate(order)}
    pts = {}
    for team, v in values.items():
        r = rank[v]
        tied = [t for t, x in values.items() if x == v]
        # ranks occupied by the tie group in a dense ranking: r .. r + len(tied) - 1 (dense: they all hold rank r)
        occupied = [r + k for k in range(len(tied))]
        pts[team] = sum(((n - o) / n) ** 2 * weight for o in occupied) / len(tied)
    return pts, {team: rank[v] for team, v in values.items()}

def main():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "total_pnl.csv"), newline="")))
    n = len(rows)
    pnl = {r["team"]: float(r["mean_pnl"]) for r in rows}
    trades = {r["team"]: int(float(r["customer_trades"])) for r in rows}
    notional = {r["team"]: float(r["customer_notional"]) for r in rows}
    elig = {t for t in pnl if pnl[t] > 0}
    a, ra = dense_points({t: round(pnl[t], 2) for t in elig}, n, P)
    cust = {t for t in elig if trades[t] >= 1}
    b, rb = dense_points({t: round(notional[t], 2) for t in cust}, n, P / 2)
    c, rc = dense_points({t: trades[t] for t in cust}, n, P / 2)
    tot = {t: a.get(t, 0) + b.get(t, 0) + c.get(t, 0) for t in pnl}
    print(f"N = {n} teams, {len(elig)} with positive average PnL, {len(cust)} also with customer trades")
    print(f"{'team':>5} {'avgPnL':>7} {'pnlRk':>5} {'vol':>9} {'volRk':>5} {'orders':>6} {'ordRk':>5} | {'pnlPts':>6} {'volPts':>6} {'ordPts':>6} {'TOTAL':>6}")
    for t in sorted(tot, key=lambda x: -tot[x]):
        mark = "  <== US" if t == "3089" else ""
        print(f"{t:>5} {pnl[t]:7.2f} {str(ra.get(t,'-')):>5} {notional[t]:9.0f} {str(rb.get(t,'-')):>5} {trades[t]:6d} {str(rc.get(t,'-')):>5} | "
              f"{a.get(t,0):6.1f} {b.get(t,0):6.1f} {c.get(t,0):6.1f} {tot[t]:6.1f}{mark}")

if __name__ == "__main__":
    main()
