"""Residual model: X_i = local formula on parents' exchange prices + e_i, e_i AR(1) with its own phi_i. Expected move of each
product over h = sum_j M_ij (1 - phi_j^h) (-e_j), M = (I - A)^-1 (residual j propagates to every descendant). Estimates phi_i
on the official sessions (split: odd sessions fit, even sessions test), compares with the leaders, and runs it as a book.

    python round5/analysis/resid_model.py
"""
import sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import book_backtest as BB  # noqa: E402
import leader_book as LB  # noqa: E402
import gap_offset as GO  # noqa: E402
F, NB, N, SD, W, A, C0 = BB.F, BB.NB, BB.N, BB.SD, BB.F["W"], LB.A, LB.C0
M = np.linalg.inv(np.eye(N) - A)


def resid(X):
    e = X - (X @ A.T + C0); e[:, :NB] = 0; return e


def fit_phi(Xs):
    num = np.zeros(N); den = np.zeros(N); var = np.zeros(N); n = 0
    for X in Xs:
        e = resid(X); num += (e[1:] * e[:-1]).sum(0); den += (e[:-1] ** 2).sum(0)
    phi = np.clip(num / (den + 1e-12), 0, .999); phi[:NB] = 0; return phi


def alpha(X, phi, h, k_move=1.):
    e = resid(X); return -(e * (1 - phi ** h)) @ M.T


def main():
    ss = BB.sessions(); data = [BB.load(s) for s in ss]
    phi = fit_phi([X for X, _, _ in data[0::2]])
    p = phi[NB:]; print(f"phi of local residuals: median {np.median(p):.3f}  p10 {np.percentile(p, 10):.3f}  p90 {np.percentile(p, 90):.3f}  min {p.min():.3f} max {p.max():.3f}")
    phi_te = fit_phi([X for X, _, _ in data[1::2]])
    print(f"   stability odd vs even sessions: corr {np.corrcoef(phi[NB:], phi_te[NB:])[0, 1]:.3f}")
    for team in ("7669", "3089"):
        ag = {}
        for s in LB.sessions()[:8]:
            X, pos, _, _ = LB.load(s, team); P = pos[50:-20, NB:]; ok = P != 0
            for h in (1, 5, 20, 100):
                a = alpha(X, phi, h)[50:-20, NB:]; ag.setdefault(h, []).append(np.mean(np.sign(P[ok]) == np.sign(a[ok])))
        print(f"team {team} agreement with resid-model alpha by h: " + ", ".join(f"h{h} {np.mean(v):.3f}" for h, v in ag.items()))
    test = data[1::2]
    print(f"books on the {len(test)} test sessions (phi from the others):")
    for h in (5, 20, 100, 1000):
        for k in (.25, .5):
            r = np.array([GO.book(X, iv, st, alpha(X, phi, h), k) for X, iv, st in test])
            print(f"  h {h:<5} k {k}: book {r[:, 0].mean():>9,.0f}  fees {r[:, 1].mean():>7,.0f}")
    for k in (.25, .5):
        r = np.array([GO.book(X, iv, st, (X[:, :NB] @ W.T + F["c"]) - X, k) for X, iv, st in test])
        print(f"  plain gap k {k}: book {r[:, 0].mean():>9,.0f}")


if __name__ == "__main__":
    main()
