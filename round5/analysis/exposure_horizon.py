"""At what horizon does the leaders' base exposure earn, and what does their position on each product follow?

    python round5/analysis/exposure_horizon.py [TEAM]
"""
import sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import leader_book as LB  # noqa: E402
F, NB, W, A, C0 = LB.F, LB.NB, LB.F["W"], LB.A, LB.C0


def main():
    team = sys.argv[1] if len(sys.argv) > 1 else "7669"
    acc = {}
    for s in LB.sessions()[:8]:
        X, pos, ev, ver = LB.load(s, team)
        T = len(X); E = pos @ W; dB = np.diff(X[:, :NB], axis=0)
        for h in (1, 2, 5, 10, 20, 50, 100):
            fwd = X[h:, :NB] - X[:-h, :NB]
            acc.setdefault(f"corr(E_t, base move t..t+{h})", []).append(np.corrcoef(E[:-h].ravel(), fwd.ravel())[0, 1])
        for h in (1, 5, 20, 100):
            back = X[h:, :NB] - X[:-h, :NB]
            acc.setdefault(f"corr(E_t, base move t-{h}..t)", []).append(np.corrcoef(E[h:].ravel(), back.ravel())[0, 1])
        # per product: which signal does sign(position) follow?
        G = (X[:, :NB] @ W.T + F["c"]) - X; L = (X @ A.T + C0) - X
        fair = X[:, :NB] @ W.T + F["c"]
        P = pos[50:-20, NB:]
        cands = {"total gap G": G, "local gap L": L, "fair 20-tick change": np.vstack([np.zeros((20, X.shape[1])), fair[20:] - fair[:-20]]),
                 "own 20-tick change": np.vstack([np.zeros((20, X.shape[1])), X[20:] - X[:-20]]),
                 "G - L (parents' gap)": G - L}
        for k, S in cands.items():
            S = S[50:-20, NB:]; ok = (np.abs(S) > 0) & (P != 0)
            acc.setdefault(f"sign(pos)=sign({k})", []).append(np.mean(np.sign(P[ok]) == np.sign(S[ok])))
        Pb = pos[50:-20, :NB]
        acc.setdefault("base products: share of time held != 0", []).append(np.mean(Pb != 0))
        acc.setdefault("formula products: share of time at |pos|>=0.9 max", []).append(np.mean(np.abs(P) >= 0.9 * np.abs(P).max(0)))
    print(f"team {team}")
    for k, v in acc.items():
        print(f"  {k:<52} {np.mean(v):+.3f}")


if __name__ == "__main__":
    main()
