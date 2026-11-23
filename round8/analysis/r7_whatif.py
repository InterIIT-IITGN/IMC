"""What-ifs on the official R7 table: replace our row and re-score with the PS rule (dense rank, r = 0 for 1st).

    python round8/analysis/r7_whatif.py
"""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
US, N, P = 3089, 23, 2500.0


def score(df):
    e = df[df.mean_pnl > 0].copy()
    pts = pd.Series(0.0, index=df.team)
    for c, w in (("mean_pnl", P), ("customer_notional", P / 2), ("customer_orders", P / 2)):
        r = e[c].rank(ascending=False, method="dense") - 1
        pts[e.team] += (((N - r) / N) ** 2 * w).to_numpy()
    return pts


base = pd.read_csv(ROOT / "r7" / "scoring.csv")
pts = score(base)
assert abs(pts[US] - 3008.03) < 0.05, pts[US]
u = base[base.team == US].iloc[0]
cases = {
    "actual R7": (u.mean_pnl, u.customer_notional, u.customer_orders),
    "R6-like: PnL 106k, R6 flow (496M / 176k)": (106175, 496.3e6, 175733),
    "R6 PnL 106k + our R7 flow": (106175, u.customer_notional, u.customer_orders),
    "PnL 75k + our R7 flow": (75000, u.customer_notional, u.customer_orders),
    "PnL 52.8k + leader flow (1.76B / 717k)": (u.mean_pnl, 1.76e9, 717308),
    "PnL 75k + 1.5x our flow": (75000, 1.5 * u.customer_notional, 1.5 * u.customer_orders),
    "PnL 40k + 1.5x our flow": (40000, 1.5 * u.customer_notional, 1.5 * u.customer_orders),
}
for name, (p, v, o) in cases.items():
    df = base.copy()
    df.loc[df.team == US, ["mean_pnl", "customer_notional", "customer_orders"]] = [p, v, o]
    s = score(df)
    print(f"{name:45s} {s[US]:7.1f}  place {int((s > s[US]).sum()) + 1}")
