"""Build round4/strategies/raj_r4_v5.py = MODEL (fitted on TRAINING rows 0..1800 only) + round4/v5/dealer_v5.py.

    python -m round4.v5.build [--out round4/strategies/raj_r4_v5.py]

MODEL holds published rules (compiled settlement formulas, direct parents, rand() shock loadings, customer types) and
training-only statistics (root per-tick log sd, local-residual AR(1) phi and variances, total-gap variances).
The bot reads no files at runtime.
"""
import argparse
import hashlib
from pathlib import Path

import numpy as np

from round4.analysis.data import prices
from round4.analysis.formulas import compile_rules
from r4.r4_participant import CUSTOMER_TYPES

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def r(x, n=6):
    return float(round(float(x), n))


def model():
    f = compile_rules()
    ids = f["ids"]
    X = np.array([[row[k] for k in ids] for row in prices("train")])     # rows 0..1800
    root = X[:, :30]
    sigma = np.maximum(np.diff(np.log(root), axis=0).std(0), 1e-5)
    parents, const = [], []
    A = np.zeros((200, 200))
    for i, k in enumerate(ids):
        d = f["local"][k] if i >= 30 else {}
        ps = [[ids.index(j), r(v)] for j, v in d.items() if j in ids and j != k]
        parents.append(ps)
        const.append(r(d.get("constant", 0.0)))
        for j, v in ps:
            A[i, j] = v
    c = np.array(const)
    E = X - X @ A.T - c                      # local residual (exchange minus own formula on parents' exchange prices)
    E[:, :30] = 0
    e0, e1 = E[:-1, 30:], E[1:, 30:]
    phi = np.clip(np.sum(e0 * e1, 0) / np.maximum(np.sum(e0 * e0, 0), 1e-12), 0.5, 0.995)
    loc_var = np.maximum(E[:, 30:].var(0), 1e-4)
    G = X[:, :30] @ f["W"].T + f["c"] - X     # total gap (rand at mean)
    tot_var = np.maximum(G.var(0), 1e-4)
    tot_var[:30] = 0
    W = [[[j, r(v)] for j, v in enumerate(row) if abs(v) > 1e-12] for row in f["W"]]
    N = [[[j, r(v)] for j, v in enumerate(row) if abs(v) > 1e-12] for row in f["N"]]
    return {"ids": ids, "parents": parents, "const": const, "W": W, "c": [r(v) for v in f["c"]], "N": N,
            "sigma": [r(v, 8) for v in sigma], "phi": [r(v) for v in phi], "loc_var": [r(v) for v in loc_var],
            "tot_var": [r(v) for v in tot_var], "types": dict(CUSTOMER_TYPES)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "round4/strategies/raj_r4_v5.py"))
    ap.add_argument("--template", default=str(HERE / "dealer_v5.py"))
    a = ap.parse_args()
    src = Path(a.template).read_text()
    head, _, body = src.partition("MODEL = None  # injected by round4/v5/build.py")
    if not body:
        raise SystemExit("template marker missing")
    text = head + "MODEL = " + repr(model()) + body
    Path(a.out).write_text(text)
    print(a.out, hashlib.sha256(text.encode()).hexdigest())


if __name__ == "__main__":
    main()
