"""Wide linear probe of a leader's position sign (formula products): fit on 4 sessions, test on 4 others. Reports the test
accuracy of the full model and of each feature group dropped.

    python round5/analysis/leader_wide.py [TEAM]
"""
import os, sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import leader_book as LB  # noqa: E402
import leader_policy as LP  # noqa: E402
import rfq_demand as RD  # noqa: E402
import resid_model as RM  # noqa: E402
F, NB, W, A, C0, M = LB.F, LB.NB, LB.F["W"], LB.A, LB.C0, RM.M


def ema(Y, hl):
    lam = .5 ** (1 / hl); e = np.zeros_like(Y)
    for t in range(1, len(Y)): e[t] = lam * e[t - 1] + (1 - lam) * (Y[t] - Y[t - 1])
    return e


def typed(s, T):
    import csv
    imp = np.zeros((T, NB))
    for r in csv.DictReader(open(f"{s}/rfq.csv")):
        typ = LP.TYPES.get(r["customer_id"], 0); t = (int(r["interval_id"]) - 1) * 10
        if typ and t < T:
            imp[t] += (1 if r["customer_side"] == "BUY" else -1) * typ * float(r["quantity"]) * W[LP.IDX[r["product_id"]]]
    return imp


def lag(Z, k): return np.vstack([np.repeat(Z[:1], k, 0), Z[:-k]])


def feats(s, X):
    T = len(X); fair = X[:, :NB] @ W.T + F["c"]; G = fair - X; L = X @ A.T + C0 - X; L[:, :NB] = 0
    g = {}
    g["gap"] = [G, lag(G, 1), lag(G, 3), lag(G, 10), lag(G, 30)]
    g["local/tree"] = [L, G @ A.T, G @ A]
    g["trend"] = [ema(X[:, :NB], h) @ W.T for h in (10, 50, 200)] + [ema(X, 50)]
    g["levels"] = [fair - fair[0], X - X[0], X[:, :NB] @ W.T - X[0, :NB] @ W.T]
    impb = typed(s, T)
    g["typed flow"] = [RD.decay(impb, 100) @ W.T, RD.decay(impb, 20) @ W.T]
    dem = RD.demand(s, T)
    g["demand"] = [RD.decay(dem, 50) @ M.T, RD.decay(dem, 200) @ M.T, RD.decay(dem, 50)]
    g["time"] = [np.repeat(np.linspace(0, 1, T)[:, None], X.shape[1], 1) * np.sign(G)]
    return g


def stack(g, groups, sel):
    cols = []
    for k in groups:
        for Z in g[k]:
            z = Z[sel][:, NB:]; cols.append(z / (z.std(0) + 1e-9))
    return np.stack(cols, -1)


def main():
    team = sys.argv[1] if len(sys.argv) > 1 else "7669"
    ss = [s for s in LB.sessions() if os.path.exists(f"{s}/rfq.csv")][:8]
    D = []
    for s in ss:
        X, pos, _, _ = LB.load(s, team); g = feats(s, X); sel = slice(60, len(X) - 20)
        D.append((g, np.sign(pos[sel, NB:]), sel))
    groups = list(D[0][0])
    def acc(gs):
        Ztr = np.vstack([stack(g, gs, sel)[y != 0] for g, y, sel in D[:4]]); ytr = np.concatenate([y[y != 0] for _, y, _ in D[:4]])
        Zte = np.vstack([stack(g, gs, sel)[y != 0] for g, y, sel in D[4:]]); yte = np.concatenate([y[y != 0] for _, y, _ in D[4:]])
        Zf = np.column_stack([Ztr, np.sign(Ztr), np.ones(len(ytr))]); b = np.linalg.lstsq(Zf, ytr, rcond=None)[0]
        Zt = np.column_stack([Zte, np.sign(Zte), np.ones(len(yte))])
        return np.mean(np.sign(Zt @ b) == yte)
    full = acc(groups); print(f"team {team}: test accuracy, all features {full:.3f}; gap only {acc(['gap']):.3f}")
    for k in groups:
        if k != "gap":
            print(f"   gap + {k:<12} {acc(['gap', k]):.3f}   all but {k:<12} {acc([x for x in groups if x != k]):.3f}")


if __name__ == "__main__":
    main()
