"""Build the Round 5 dealer from the Round 4 submission: MODEL for products P001-P300 + the R4 code with its sizes generalised.

    python round5/build_r5.py                       # -> round5/strategies/iit_r5_v1.py (no customer types)
    python round5/build_r5.py --types weak --out round5/strategies/iit_r5_v1t.py

MODEL = the published R5 settlement rules (compiled exactly by round5/formulas.py, Raj's compiler) + statistics of the
TRAINING rows 0..1800 of r5/r5_data.csv only (same split policy as round4/DATA_POLICY.md). Same keys as Raj's R4 build
(round4/v5/build.py) plus "nb", the number of base (LAST_PRICE) products.

The code is round4/final_submission/3089_round4.py (iit_hybrid_v1) with every literal 30 (the R4 base count) replaced by
NB = MODEL["nb"]; nothing else changes. The 200 caps stay: they are the runner's limit of 200 actions per call.
Customer types are not published for R5 (round5/README.md): --types none (default) or weak (the four ids whose
history markouts agree in both halves: MW1V, VN9G dumb; UD5M, BL2Y smart).
"""
import argparse
import csv
import hashlib
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "round5"))
from formulas import compile_rules  # noqa: E402

TEMPLATE = ROOT / "round4" / "final_submission" / "3089_round4.py"
TYPES = {"none": {}, "weak": {"MW1V": "dumb", "VN9G": "dumb", "UD5M": "smart", "BL2Y": "smart"}}
TRAIN_ROWS = 1801

# (old, new, expected count) on the R4 code: every literal 30 is the base-product count
SIZE_EDITS = [
    ("np.zeros((n, 30))", "np.zeros((n, NB))", 2),
    ("[30:]", "[NB:]", 10),
    ("[:30]", "[:NB]", 5),
    ("np.zeros(30)", "np.zeros(NB)", 1),
    ("bucket = (i < 30,", "bucket = (i < NB,", 1),
]


def r(x, n=6):
    return float(round(float(x), n))


def model(types):
    f = compile_rules(rnd="r5")
    ids, roots = f["ids"], f["roots"]
    nb = len(roots)
    if list(ids[:nb]) != list(roots):
        raise SystemExit("the base products must be the first columns")
    with open(ROOT / "r5" / "r5_data.csv", newline="") as fh:
        rows = list(csv.DictReader(fh))[:TRAIN_ROWS]
    X = np.array([[float(row[k]) for k in ids] for row in rows])
    n = len(ids)
    sigma = np.maximum(np.diff(np.log(X[:, :nb]), axis=0).std(0), 1e-5)
    parents, const = [], []
    A = np.zeros((n, n))
    for i, k in enumerate(ids):
        d = f["local"][k] if i >= nb else {}
        ps = [[ids.index(j), r(v)] for j, v in d.items() if j in ids and j != k]
        parents.append(ps)
        const.append(r(d.get("constant", 0.0)))
        for j, v in ps:
            A[i, j] = v
    c = np.array(const)
    E = X - X @ A.T - c                      # local residual: exchange minus own formula on the parents' exchange prices
    E[:, :nb] = 0
    e0, e1 = E[:-1, nb:], E[1:, nb:]
    phi = np.clip(np.sum(e0 * e1, 0) / np.maximum(np.sum(e0 * e0, 0), 1e-12), 0.5, 0.995)
    loc_var = np.maximum(E[:, nb:].var(0), 1e-4)
    G = X[:, :nb] @ f["W"].T + f["c"] - X     # total gap (rand at its mean)
    tot_var = np.maximum(G.var(0), 1e-4)
    tot_var[:nb] = 0
    W = [[[j, r(v)] for j, v in enumerate(row) if abs(v) > 1e-12] for row in f["W"]]
    N = [[[j, r(v)] for j, v in enumerate(row) if abs(v) > 1e-12] for row in f["N"]]
    return {"ids": ids, "nb": nb, "parents": parents, "const": const, "W": W, "c": [r(v) for v in f["c"]], "N": N,
            "sigma": [r(v, 8) for v in sigma], "phi": [r(v) for v in phi], "loc_var": [r(v) for v in loc_var],
            "tot_var": [r(v) for v in tot_var], "types": dict(TYPES[types])}


def code(src, m):
    lines = src.splitlines(keepends=True)
    idx = [i for i, l in enumerate(lines) if l.startswith("MODEL = {")]
    if len(idx) != 1:
        raise SystemExit("expected one MODEL line in the template")
    lines[idx[0]] = "MODEL = " + repr(m) + "\nNB = MODEL[\"nb\"]          # number of base (LAST_PRICE) products\n"
    text = "".join(lines)
    for old, new, count in SIZE_EDITS:
        got = text.count(old)
        if got != count:
            raise SystemExit(f"template changed: {old!r} found {got} times, expected {count}")
        text = text.replace(old, new)
    text = text.replace('"""iit_3089 Round 4 dealer:', '"""iit_3089 Round 5 dealer (R4 submission ported by round5/build_r5.py):', 1)
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--types", default="none", choices=sorted(TYPES))
    ap.add_argument("--out", default=str(ROOT / "round5" / "strategies" / "iit_r5_v1.py"))
    a = ap.parse_args()
    text = code(TEMPLATE.read_text(encoding="utf-8"), model(a.types))
    out = Path(a.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(out.relative_to(ROOT), hashlib.sha256(text.encode()).hexdigest()[:16], f"{len(text) / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
