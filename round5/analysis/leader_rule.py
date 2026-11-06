"""Recover the leaders' position rule: regress sign(position) of each formula product on the gap and trend features.

    python round5/analysis/leader_rule.py [TEAM]
"""
import sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import leader_book as LB  # noqa: E402
F, NB, W = LB.F, LB.NB, LB.F["W"]
K = (10, 50, 100, 200, 400)


def feats(X):
    fair = X[:, :NB] @ W.T + F["c"]; G = fair - X
    out = {"G": G}
    for k in K:
        d = np.vstack([np.zeros((k, X.shape[1])), fair[k:] - fair[:-k]]); out[f"dfair{k}"] = d
    for k in (50, 200):
        e = np.vstack([np.zeros((k, X.shape[1])), fair[k:] - fair[:1].repeat(1, 0) * 0 - fair[:-k]])
    out["dfair_sofar"] = fair - fair[0]
    return out


def main():
    team = sys.argv[1] if len(sys.argv) > 1 else "7669"
    Zs, ys = [], []
    for s in LB.sessions():
        X, pos, _, _ = LB.load(s, team)
        f = feats(X); m = slice(400, len(X) - 20)
        P = pos[m, NB:]; ok = P != 0
        sd = {k: v[:, NB:].std(0) + 1e-9 for k, v in f.items()}
        Z = np.stack([f[k][m, NB:] / sd[k] for k in f], -1)[ok]
        Zs.append(Z); ys.append(np.sign(P[ok]))
    Z, y = np.vstack(Zs), np.concatenate(ys); names = list(feats(X))
    b = np.linalg.lstsq(np.column_stack([Z, np.ones(len(y))]), y, rcond=None)[0]
    acc = np.mean(np.sign(np.column_stack([Z, np.ones(len(y))]) @ b) == y)
    print(f"team {team}: joint sign accuracy {acc:.3f}; coefs " + ", ".join(f"{k} {v:+.3f}" for k, v in zip(names, b)))
    for i, k in enumerate(names):
        print(f"   single {k:<12} acc {np.mean(np.sign(Z[:, i]) == y):.3f}")
    # best simple mix G + w * dfair_k
    for k in K:
        j = names.index(f"dfair{k}")
        best = max(((np.mean(np.sign(Z[:, 0] + w * Z[:, j]) == y), w) for w in (0.1, .25, .5, 1, 2, 4)))
        print(f"   G + w*dfair{k}: best acc {best[0]:.3f} at w={best[1]}")


if __name__ == "__main__":
    main()
