"""What triggers a leader's flip? Logistic fit of P(flip at t | at a limit) on features signed against the current position.

    python round5/analysis/leader_flips.py [TEAM]
"""
import sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import leader_book as LB  # noqa: E402
F, NB, W, A, C0 = LB.F, LB.NB, LB.F["W"], LB.A, LB.C0


def ema(Y, hl):
    lam = .5 ** (1 / hl); out = np.zeros_like(Y); d = np.vstack([np.zeros((1, Y.shape[1])), np.diff(Y, axis=0)])
    for t in range(1, len(Y)): out[t] = lam * out[t - 1] + (1 - lam) * d[t]
    return out


def main():
    team = sys.argv[1] if len(sys.argv) > 1 else "7669"
    rows, ys = [], []
    names = None
    for s in LB.sessions():
        X, pos, _, _ = LB.load(s, team)
        fair = X[:, :NB] @ W.T + F["c"]; G = fair - X; L = X @ A.T + C0 - X
        sdG = G[:, NB:].std(0) + 1e-9
        fe = {"G/sd": G / np.r_[np.ones(NB), sdG], "L/sd": L / np.r_[np.ones(NB), sdG],
              "Gch/sd": (G @ A) / np.r_[np.ones(NB), sdG]}
        for hl in (10, 50, 200):
            m = ema(X[:, :NB], hl) @ W.T
            fe[f"mom{hl}"] = m / (np.abs(m[:, NB:]).mean() + 1e-9)
        fe["dG1/sd"] = np.vstack([np.zeros((1, X.shape[1])), np.diff(G, axis=0)]) / np.r_[np.ones(NB), sdG]
        names = list(fe)
        P = pos[:, NB:]; cur = np.sign(P[:-1]); nxt = np.sign(P[1:])
        ok = (cur != 0) & (np.abs(P[:-1]) >= .9 * np.abs(P).max(0))
        flip = (nxt == -cur) & ok
        Z = np.stack([-cur * fe[k][1:, NB:] for k in names], -1)   # + = feature argues for flipping
        rows.append(Z[ok]); ys.append(flip[ok].astype(float))
    Z = np.vstack(rows); y = np.concatenate(ys)
    mu, sd = Z.mean(0), Z.std(0) + 1e-9; Zs = (Z - mu) / sd
    w = np.zeros(Zs.shape[1]); b = np.log(y.mean() / (1 - y.mean()))
    for _ in range(300):                                           # plain Newton steps would be faster; GD is enough here
        p = 1 / (1 + np.exp(-(Zs @ w + b))); g = Zs.T @ (p - y) / len(y); w -= 2. * g; b -= 2. * (p - y).mean()
    p = 1 / (1 + np.exp(-(Zs @ w + b)))
    from itertools import combinations
    auc = lambda sc: (np.argsort(np.argsort(sc))[y == 1].mean() - (y.sum() - 1) / 2) / (len(y) - y.sum())
    print(f"team {team}: {len(y):,} at-limit rows, flip rate {y.mean():.4f}; joint AUC {auc(p):.3f}")
    for k, wk, j in zip(names, w, range(len(names))):
        print(f"   {k:<8} std coef {wk:+.3f}  single AUC {auc(Zs[:, j]):.3f}  mean on flips {Z[y==1, j].mean():+.3f} vs non {Z[y==0, j].mean():+.3f}")


if __name__ == "__main__":
    main()
