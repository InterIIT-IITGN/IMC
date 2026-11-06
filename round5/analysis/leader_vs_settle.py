"""Do the leaders' positions follow the true settlement value (incl. the session's rand draws) rather than the formula at mean?

    python round5/analysis/leader_vs_settle.py TEAM ...
"""
import csv, os, sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import leader_book as LB  # noqa: E402
F, NB, W, IDS = LB.F, LB.NB, LB.F["W"], LB.IDS


def main():
    for team in sys.argv[1:] or ["7669", "3089"]:
        acc = {}
        for s in LB.sessions():
            if not os.path.exists(f"{s}/settlement_value.csv"):
                continue
            st = {}
            for r in csv.DictReader(open(f"{s}/settlement_value.csv")):
                st.setdefault(r["product_id"], float(r["settlement_price"]))
            S = np.array([st[k] for k in IDS])
            X, pos, _, _ = LB.load(s, team)
            fair = X[:, :NB] @ W.T + F["c"]
            fair_end = X[-1, :NB] @ W.T + F["c"]
            m = slice(50, len(X) - 20)
            P = pos[m]; ok = P[:, NB:] != 0
            for name, sig in {"settle - X_t": S - X, "fair_t - X_t (gap)": fair - X, "settle - fair_end (rand part)": np.broadcast_to(S - fair_end, X.shape),
                              "fair_end - X_t (perfect base foresight)": fair_end - X}.items():
                acc.setdefault(name, []).append(np.mean(np.sign(P[:, NB:][ok]) == np.sign(sig[m, NB:][ok])))
            # base products
            okb = P[:, :NB] != 0
            acc.setdefault("BASES: sign(pos)=sign(settle - X_t)", []).append(np.mean(np.sign(P[:, :NB][okb]) == np.sign((S - X)[m, :NB][okb])))
            E = P @ W
            acc.setdefault("net base exposure sign = sign(settle_base - X_base_t)", []).append(np.mean(np.sign(E) == np.sign((S - X)[m, :NB])))
            acc.setdefault("final position sign = sign(settle - X_last) (formula)", []).append(np.mean(np.sign(pos[-1, NB:]) == np.sign((S - X[-1])[NB:])))
        print(f"team {team} ({len(acc[next(iter(acc))])} sessions with settlement + trades)")
        for k, v in acc.items():
            print(f"   {k:<58} {np.mean(v):.3f}")


if __name__ == "__main__":
    main()
