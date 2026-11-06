"""Per formula depth: how often a team's position sign agrees with the gap, the base trend through W, and the realised future
move of the product (oracle, h ticks), and how much PnL per unit-tick its positions earn.

    python round5/analysis/leader_depth_signs.py TEAM ...
"""
import sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import leader_book as LB  # noqa: E402
import leader_replay_book as LR  # noqa: E402
F, NB, W = LB.F, LB.NB, LB.F["W"]; depth = LR.depth


def main():
    for team in sys.argv[1:] or ["7669", "3089"]:
        res = {}
        for s in LB.sessions()[:8]:
            X, pos, _, _ = LB.load(s, team); T = len(X)
            G = (X[:, :NB] @ W.T + F["c"]) - X
            mom = LB_ema(X[:, :NB], 50) @ W.T
            for h in (10, 100):
                fut = np.vstack([X[h:] - X[:-h], np.zeros((h, X.shape[1]))])
                res.setdefault(f"fut{h}", []).append(agree(pos, fut, T))
            res.setdefault("gap", []).append(agree(pos, G, T))
            res.setdefault("trend", []).append(agree(pos, mom, T))
            res.setdefault("G vs fut10 (signal quality)", []).append(agree(G, np.vstack([X[10:] - X[:-10], np.zeros((10, X.shape[1]))]), T))
        print(f"team {team}: rows = depth 0..6+, columns = share agreeing")
        for k, v in res.items():
            print(f"   {k:<28}" + " ".join(f"{x:.3f}" for x in np.mean(v, 0)))


def agree(P, S, T):
    m = slice(50, T - 110); out = []
    for d in range(7):
        sel = (depth == d) if d < 6 else (depth >= 6)
        p, s = P[m][:, sel], S[m][:, sel]; ok = (p != 0) & (s != 0)
        out.append(np.mean(np.sign(p[ok]) == np.sign(s[ok])) if ok.any() else np.nan)
    return out


def LB_ema(Y, hl):
    lam = .5 ** (1 / hl); e = np.zeros_like(Y)
    for t in range(1, len(Y)): e[t] = lam * e[t - 1] + (1 - lam) * (Y[t] - Y[t - 1])
    return e


if __name__ == "__main__":
    main()
