"""Where does a team's customer flow lose money? Per customer id and per product depth: PnL of the team's customer fills
valued at settlement (dealer side) and vs the exchange price at the fill (the immediate edge), per session.

    python round5/analysis/cust_cost.py [TEAM]
"""
import collections, csv, os, sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import book_backtest as BB  # noqa: E402
import leader_replay_book as LR  # noqa: E402
IDX = {k: i for i, k in enumerate(BB.IDS)}; NB = BB.NB


def main():
    team = sys.argv[1] if len(sys.argv) > 1 else "3089"
    ss = [s for s in BB.sessions() if os.path.exists(f"{s}/trades.csv")]
    by = collections.defaultdict(lambda: np.zeros(4)); dep = collections.defaultdict(lambda: np.zeros(4))
    for s in ss:
        X, iv, st = BB.load(s)
        row = {int(r["price_version"]): i for i, r in enumerate(csv.DictReader(open(f"{s}/exchange_prices.csv")))}
        for t in csv.DictReader(open(f"{s}/trades.csv")):
            if t["team"] != team or t["counterparty"] != "customer": continue
            j = IDX[t["product_id"]]; sg = 1 if t["side"] == "BUY" else -1; q = float(t["quantity"]); p = float(t["price"])
            x = X[row[int(t["price_version"])], j]
            a = by[t["customer_id"]]; a += [sg * q * (st[j] - p), sg * q * (x - p), q * p, 1]
            d = dep[min(LR.depth[j], 6)]; d += [sg * q * (st[j] - p), sg * q * (x - p), 1, q * p]
    n = len(ss)
    print(f"team {team}, {n} sessions: customer fills per session")
    tot = sum(by.values())
    print(f"  ALL     vs settlement {tot[0] / n:>9,.0f}  vs exchange at fill {tot[1] / n:>9,.0f}  notional {tot[2] / n / 1e6:5.2f}M  fills {tot[3] / n:5.0f}")
    for c, a in sorted(by.items(), key=lambda kv: kv[1][0]):
        print(f"  {c:<6}  vs settlement {a[0] / n:>9,.0f}  vs exchange at fill {a[1] / n:>9,.0f}  notional {a[2] / n / 1e6:5.2f}M  fills {a[3] / n:5.0f}"
              f"  per 1M notional {a[0] / a[2] * 1e6:>8,.0f}")
    for d, a in sorted(dep.items()):
        print(f"  depth {d}{'+' if d == 6 else ' '}  vs settlement {a[0] / n:>9,.0f}  vs exchange {a[1] / n:>9,.0f}  fills {a[2] / n:5.0f}"
              f"  notional {a[3] / n / 1e6:5.2f}M  cost per fill {a[1] / a[2]:>6.0f}  per 1M notional {a[1] / a[3] * 1e6:>7,.0f}  notional per fill {a[3] / a[2]:>6,.0f}")


if __name__ == "__main__":
    main()
