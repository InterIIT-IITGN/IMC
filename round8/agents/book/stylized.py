"""Stylized single-product check of the book's sizing under persistent impact (no rivals, no noise).

One RFQ pulse predicts a log move m that the fair plays out linearly over h = 6 intervals (m (h - t) / h is left at
interval t). Lots walk the book (lot i of an order costs i / k more), each order's impact n / k persists with a factor
rho per interval (0.81 = R8's ~16.8 s half-life over a 5 s interval), fee f per lot. Positions are held to settlement.

Compares the profit of the best schedule (quadratic program, n_t >= 0) with the baseline's per-interval rule
n_t = k (m_t - f - w x own residual impact) / gamma for gamma 1..3 and own-impact weight w 1.0 / 1.5.

    python round8/agents/book/stylized.py
"""
import numpy as np

H, RHO, F, K = 6, 0.81, 2.5e-4, 10000.0


def profit(n, m):
    imp, p = 0.0, 0.0
    for t in range(len(n)):
        mt = m * (H - t) / H if t < H else 0.0
        p += n[t] * (mt - F * np.sign(n[t]) - n[t] / (2 * K) - imp)
        imp = RHO * (imp + n[t] / K)
    return p


def optimal(m, T=H):
    a = np.array([m * (H - t) / H - F for t in range(T)])
    M = np.array([[RHO ** abs(t - s) / K for s in range(T)] for t in range(T)])
    act = np.ones(T, bool)
    n = np.zeros(T)
    for _ in range(50):
        n = np.zeros(T)
        idx = np.nonzero(act)[0]
        n[idx] = np.linalg.solve(M[np.ix_(idx, idx)], a[idx])
        if (n[idx] >= -1e-12).all():
            break
        act[idx[n[idx] < 0]] = False
    return n


def rule(m, gamma, w, T=H):
    n, imp = [], 0.0
    for t in range(T):
        mt = m * (H - t) / H
        e = mt - w * imp
        net = abs(e) - F
        q = np.sign(e) * K * net / gamma if net > 0 else 0.0
        n.append(q)
        imp = RHO * (imp + q / K)
    return np.array(n)


if __name__ == "__main__":
    for m in (10e-4, 20e-4, 30e-4, 60e-4):
        nopt = optimal(m)
        best = profit(nopt, m)
        print(f"m = {m * 1e4:.0f} bps: best schedule {np.round(nopt, 1)} profit {best:.4f}")
        for gamma in (1.0, 1.5, 2.0, 2.5, 3.0):
            cells = []
            for w in (1.0, 1.5):
                n = rule(m, gamma, w)
                cells.append(f"w {w}: {profit(n, m) / best:6.1%} of best, lots {np.round(n, 1)}")
            print(f"   gamma {gamma}: " + " | ".join(cells))
