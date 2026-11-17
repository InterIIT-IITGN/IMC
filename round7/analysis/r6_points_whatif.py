"""R6 official table: derived per-team metrics and what-if points for us (3089) under the quadratic PS rule.
    python round7/analysis/r6_points_whatif.py
What-ifs scale our PnL / orders / notional by the ratios measured in the live-like sim arena (round7/R6_RESULTS.md)."""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
P = 2500.0


def points(pnl, orders, notional):
    n = len(pnl)

    def score(v, el, w):
        out = np.zeros(n); rank = {x: i for i, x in enumerate(sorted(set(v[el]), reverse=True))}
        for i in np.where(el)[0]:
            out[i] = ((n - rank[v[i]]) / n) ** 2 * w
        return out
    pos = pnl > 0; fl = pos & (orders > 0)
    return score(pnl, pos, P), score(notional, fl, P / 2), score(orders, fl, P / 2)


def main():
    t = pd.read_csv(ROOT / "r6" / "total_pnl.csv")
    t["fees"] = t.fees_paid / t.sessions; t["pen"] = t.penalties_paid / t.sessions
    t["ex_notional_M"] = t.fees / 2e-4 / 1e6                       # fee = 2 bps of notional on every product
    t["fills"] = t.customer_trades / t.sessions; t["cust_notional_M"] = t.customer_notional / t.sessions / 1e6
    t["share_pct"] = 100 * t.customer_trades / t.customer_trades.sum()
    t["notional_per_fill"] = t.customer_notional / t.customer_trades.clip(lower=1)
    t["net_bps_of_ex"] = t.mean_pnl / (t.ex_notional_M * 1e6) * 1e4
    cols = ["team", "mean_pnl", "std_pnl", "min_pnl", "sessions_positive", "fees", "pen", "ex_notional_M", "net_bps_of_ex", "fills",
            "share_pct", "cust_notional_M", "notional_per_fill"]
    pd.set_option("display.width", 250)
    print(t.sort_values("mean_pnl", ascending=False)[cols].round(1).to_string(index=False))
    pnl = t.mean_pnl.to_numpy(float); od = t.customer_trades.to_numpy(float); nt = t.customer_notional.to_numpy(float)
    me = int(np.where(t.team == 3089)[0][0])
    a, b, c = points(pnl, od, nt)
    print(f"\nactual: PnL {a[me]:.0f} + volume {b[me]:.0f} + orders {c[me]:.0f} = {a[me] + b[me] + c[me]:.0f}")
    print(f"{'what-if (us only; others unchanged)':46s} {'PnL':>6s} {'vol':>6s} {'ord':>6s} {'total':>7s} {'diff':>6s}")
    base = a[me] + b[me] + c[me]
    for label, fp, fo, fn in [("PnL x1.09 (pass 7882)", 1.09, 1, 1), ("PnL x1.36 (pass 8511)", 1.36, 1, 1),
                              ("flow lf20_b10: PnL x0.85, ord x1.52, notl x1.61", 0.85, 1.52, 1.61),
                              ("flow lf35_b20: PnL x0.80, ord x2.10, notl x2.19", 0.80, 2.10, 2.19),
                              ("same flow at no PnL cost", 1.0, 2.10, 2.19),
                              ("E46 400-int F1 (lf35_b20): x0.84, x1.98, x2.26", 0.84, 1.98, 2.26),
                              ("E46 400-int F2 (lf60_b40): x0.72, x2.87, x3.10", 0.72, 2.87, 3.10),
                              ("flow x3.6 (match 7882/2792), PnL x0.8", 0.8, 3.6, 3.6),
                              ("flow x3.6 and PnL x1.09", 1.09, 3.6, 3.6)]:
        p2, o2, n2 = pnl.copy(), od.copy(), nt.copy()
        p2[me] *= fp; o2[me] *= fo; n2[me] *= fn
        x, y, z = points(p2, o2, n2)
        print(f"{label:46s} {x[me]:6.0f} {y[me]:6.0f} {z[me]:6.0f} {x[me] + y[me] + z[me]:7.0f} {x[me] + y[me] + z[me] - base:+6.0f}")


if __name__ == "__main__":
    main()
