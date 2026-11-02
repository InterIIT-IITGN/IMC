"""Fit the local-residual price structure on TRAINING rows only (0..1800).

Exchange price of a formula product = its own settlement formula evaluated on its direct parents' EXCHANGE
prices (rand terms at their mean) + a local residual. The local residuals are close to independent AR(1)
processes (innovation cross-correlation 0.019 mean, 0.095 max on train), unlike the total-formula gaps.

    python -m round4.v5.fit_local        # writes round4/v5/local_params.json
"""
import json
from pathlib import Path

import numpy as np

from round4.analysis.data import prices
from round4.sim import r4sim as S

HERE = Path(__file__).resolve().parent
OUT = HERE / "local_params.json"


def local_matrix():
    """A (200x200, strictly lower-triangular in rule order) and c (rand at mean) with p = A p + c + e for formula rows."""
    A = np.zeros((200, 200))
    c = np.zeros(200)
    for pid, (terms, const, rands) in S.RULE_TEXT.items():
        i = S.IDX[pid]
        c[i] = const + sum((lo + hi) / 2 for lo, hi in rands)
        for q, w in terms.items():
            A[i, S.IDX[q]] += w
    return A, c


def fit():
    X = np.array([[r[p] for p in S.PIDS] for r in prices("train")])
    A, c = local_matrix()
    E = (X - X @ A.T - c)[:, 30:]                   # local residuals of the 170 formula products
    e0, e1 = E[:-1], E[1:]
    phi = np.sum(e0 * e1, 0) / np.maximum(np.sum(e0 * e0, 0), 1e-12)
    phi = np.clip(phi, 0.5, 0.995)
    inn = (e1 - phi * e0).std(0)
    innov = e1 - phi * e0
    C = np.corrcoef(innov.T)
    off = np.abs(C[~np.eye(170, dtype=bool)])
    return {"phi": phi.tolist(), "inn": inn.tolist(), "sd": E.std(0).tolist(), "mean": E.mean(0).tolist(),
            "diagnostics": {"phi_median": float(np.median(phi)), "innov_offdiag_mean": float(off.mean()),
                            "innov_offdiag_max": float(off.max())},
            "provenance": "round4.analysis.data.prices('train') rows 0..1800 only"}


if __name__ == "__main__":
    out = fit()
    OUT.write_text(json.dumps(out))
    print(out["diagnostics"])
