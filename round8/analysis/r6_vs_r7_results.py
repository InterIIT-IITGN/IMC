"""Our official R6 vs R7 results, ranking by ranking (PS quadratic rule, N = 23, P = 2,500).

    python round8/analysis/r6_vs_r7_results.py
"""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
pd.set_option("display.width", 250)
US, N, P = 3089, 23, 2500.0
cols = ["mean_pnl", "customer_notional", "customer_orders"]


def ranks(df):
    e = df[df.mean_pnl > 0].copy()
    for c in cols:
        e["r_" + c] = e[c].rank(ascending=False, method="dense").astype(int)
    return e


for rn in ("r6", "r7"):
    df = pd.read_csv(ROOT / rn / "scoring.csv")
    e = ranks(df)
    u = e[e.team == US].iloc[0]
    print(f"\n==== {rn.upper()}: {len(e)} eligible of {len(df)}; us rank {int(df[df.team == US]['rank'].iloc[0])}, total {u.total_points:.1f}"
          f" (pnl {u.points_pnl:.0f} / vol {u.points_volume:.0f} / ord {u.points_orders:.0f})")
    for c in cols:
        top = e.sort_values(c, ascending=False).iloc[0]
        print(f"  {c:18s} us {u[c]:>15,.0f} rank {int(u['r_' + c]):2d} | leader {int(top.team)} {top[c]:>15,.0f} | us/leader {u[c] / top[c]:.2f}"
              f" | field median (eligible) {e[c].median():>15,.0f}")
    print(f"  notional per order: us {u.customer_notional / u.customer_orders:,.0f}  field median {(e.customer_notional / e.customer_orders).median():,.0f}")
    top5 = df.head(6)[["rank", "team", "mean_pnl", "customer_notional", "customer_orders", "points_pnl", "points_volume", "points_orders", "total_points"]]
    print(top5.to_string(index=False))

a = pd.read_csv(ROOT / "r6" / "scoring.csv").set_index("team"); b = pd.read_csv(ROOT / "r7" / "scoring.csv").set_index("team")
j = a[cols + ["total_points"]].join(b[cols + ["total_points"]], lsuffix="_r6", rsuffix="_r7", how="inner")
j["d_points"] = j.total_points_r7 - j.total_points_r6
for c in cols:
    j["x_" + c] = j[c + "_r7"] / j[c + "_r6"]
print("\nR7 / R6 ratio per team (top-10 of R7 plus us):")
keep = list(b.head(10).index) + ([US] if US not in b.head(10).index else [])
print(j.loc[keep, ["total_points_r6", "total_points_r7", "d_points", "x_mean_pnl", "x_customer_notional", "x_customer_orders"]].round(2).to_string())
print("\nfield medians R6 -> R7 (all teams with positive PnL in both):")
pos = j[(j.mean_pnl_r6 > 0) & (j.mean_pnl_r7 > 0)]
print(pos[["x_mean_pnl", "x_customer_notional", "x_customer_orders"]].median().round(2).to_string())
