"""What predicts the next moves of formula products' exchange prices? Fit on R4 training rows, test on the official sessions.

    python round5/analysis/predict.py [--h 5] [--round r4]

Features per formula product (z-scored per product on the training rows): total gap G (fair - exchange, rand at mean),
local gap L (formula on direct parents' exchange prices - exchange), lagged G, parents' total gaps through the local formula,
children's gaps mapped back (sum over children c of A[c, i] * G_c), own past return, fair-value past return. Pooled OLS of the
h-tick future exchange move (in per-tick sd units) on all features; reports the out-of-sample correlation of each single
feature and of the joint fit on the official sessions.
"""
import argparse
import csv
import glob
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "round5"))
from formulas import compile_rules  # noqa: E402


def setup(rnd):
    f = compile_rules(rnd=rnd); ids = f["ids"]; nb = len(f["roots"]); n = len(ids)
    A = np.zeros((n, n)); c0 = np.zeros(n)
    for i, k in enumerate(ids[nb:], nb):
        for j, v in f["local"][k].items():
            if j in ids: A[i, ids.index(j)] = v
            elif j == "constant": c0[i] = v
    return f, ids, nb, A, c0


def features(X, f, nb, A, c0):
    fair = X[:, :nb] @ f["W"].T + f["c"]
    G = fair - X
    L = X @ A.T + c0 - X; L[:, :nb] = 0
    lag = lambda Z, k: np.vstack([np.repeat(Z[:1], k, 0), Z[:-k]])
    Gpar = G @ A.T                      # parents' gaps through the local formula (how far the parents are off)
    Gch = G @ A                         # children's gaps mapped back onto each product
    r5 = X - lag(X, 5); f5 = fair - lag(fair, 5)
    return {"G": G, "G_l1": lag(G, 1), "G_l5": lag(G, 5), "G_l20": lag(G, 20), "L": L, "Gpar": Gpar, "Gch": Gch,
            "ret5": r5, "fairret5": f5, "dG5": G - lag(G, 5)}


def design(X, h, f, nb, A, c0, scale=None):
    F = features(X, f, nb, A, c0)
    y = (np.vstack([X[h:], np.repeat(X[-1:], h, 0)]) - X)[:-h, nb:]
    names = list(F)
    if scale is None:
        scale = {k: F[k][:, nb:].std(0) + 1e-9 for k in names}
        scale["y"] = np.diff(X, axis=0)[:, nb:].std(0) * np.sqrt(h) + 1e-9
    Z = np.stack([F[k][:-h, nb:] / scale[k] for k in names], -1)          # (T, products, features)
    return Z.reshape(-1, len(names)), (y / scale["y"]).ravel(), names, scale


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--h", type=int, default=5)
    ap.add_argument("--round", default="r4")
    a = ap.parse_args()
    f, ids, nb, A, c0 = setup(a.round)
    Xt = np.array([[float(r[k]) for k in ids] for r in list(csv.DictReader(open(ROOT / a.round / f"{a.round}_data.csv")))[:1801]])
    Z, y, names, scale = design(Xt, a.h, f, nb, A, c0)
    beta = np.linalg.lstsq(np.column_stack([Z, np.ones(len(y))]), y, rcond=None)[0]
    print(f"h={a.h}: training fit (rows 0-1800), joint corr {np.corrcoef(np.column_stack([Z, np.ones(len(y))]) @ beta, y)[0, 1]:.3f}")
    print("  betas:", {k: round(float(b), 3) for k, b in zip(names, beta)})
    D = ROOT / a.round / "official" / "sessions"
    tests = [s for s in sorted(glob.glob(str(D / "session_*"))) if os.path.exists(f"{s}/exchange_prices.csv")][:8]
    if not tests:
        return
    Zs, ys = [], []
    for s in tests:
        X = np.array([[float(r[k]) for k in ids] for r in csv.DictReader(open(f"{s}/exchange_prices.csv"))])
        z, yy, _, _ = design(X, a.h, f, nb, A, c0, scale)
        Zs.append(z); ys.append(yy)
    Z, y = np.vstack(Zs), np.concatenate(ys)
    print(f"  out of sample ({len(tests)} official sessions): joint corr {np.corrcoef(np.column_stack([Z, np.ones(len(y))]) @ beta, y)[0, 1]:.3f}")
    print("  single-feature corr:", {k: round(float(np.corrcoef(Z[:, i], y)[0, 1]), 3) for i, k in enumerate(names)})


if __name__ == "__main__":
    main()
