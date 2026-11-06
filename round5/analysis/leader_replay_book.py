"""Value a team's actual positions (from the official trades) with the offline engine, and split the PnL by product depth in
the formula tree and by component (gap reversion vs base exposure). Then swap: the leader's positions on our signal products.

    python round5/analysis/leader_replay_book.py TEAM ...
"""
import csv, os, sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import leader_book as LB  # noqa: E402
import book_backtest as BB  # noqa: E402
F, NB, W, IDS, A = LB.F, LB.NB, LB.F["W"], LB.IDS, LB.A
N = len(IDS)
depth = np.zeros(N, int)
for i in range(NB, N):
    ps = np.nonzero(A[i])[0]
    depth[i] = 1 + max(depth[p] for p in ps) if len(ps) else 1


def settle_of(s):
    st = {}
    for r in csv.DictReader(open(f"{s}/settlement_value.csv")):
        st.setdefault(r["product_id"], float(r["settlement_price"]))
    return np.array([st[k] for k in IDS])


def main():
    teams = sys.argv[1:] or ["7669", "3089"]
    ss = [s for s in LB.sessions() if os.path.exists(f"{s}/settlement_value.csv")]
    print(f"{len(ss)} sessions; products per depth: {np.bincount(depth)}")
    for team in teams:
        tot = np.zeros(N); gapc = np.zeros(N); expc = np.zeros(N); fees = 0.
        for s in ss:
            X, pos, _, _ = LB.load(s, team); S = settle_of(s)
            Xe = np.vstack([X, S])                          # settlement as the last "price"
            P = np.vstack([np.zeros((1, N)), pos])          # position held from row t to t+1
            dX = np.diff(Xe, axis=0)                        # (T, N)
            pnl = (pos * dX)                                # mark-to-market per product per step
            tot += pnl.sum(0)
            fair = np.vstack([X[:, :NB] @ W.T + F["c"], S]) # settlement treated as fair at the end
            dfair = np.diff(fair, axis=0)
            expc += (pos * dfair).sum(0)
            gapc += (pos * (dX - dfair)).sum(0)
            fees += (np.abs(np.diff(P, axis=0)) @ BB.FEE).sum()
        n = len(ss)
        print(f"team {team}: book before fees {tot.sum() / n:,.0f}, fees {fees / n:,.0f}; exposure part {expc.sum() / n:,.0f}, gap part {gapc.sum() / n:,.0f}")
        for d in range(depth.max() + 1):
            m = depth == d
            print(f"   depth {d}: n {m.sum():>3}  total {tot[m].sum() / n:>9,.0f}  exposure {expc[m].sum() / n:>9,.0f}  gap {gapc[m].sum() / n:>9,.0f}")


if __name__ == "__main__":
    main()
