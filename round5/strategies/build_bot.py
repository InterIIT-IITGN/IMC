"""Build a single-file bot from r5_core.py: embeds MODEL (R4 + R5 settlement rules, gap sd / tick sd priors from the
TRAIN rows of each history, customer types from round5/EDA.md) in place of the `MODEL = {}` line.

    python round5/strategies/build_bot.py [--out round5/strategies/kalp_r5_v1.py] [--defaults '{"a": 2}']
--defaults rewrites constructor defaults (all parameters must stay defaulted: the organisers construct Dealer()).
"""
import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round5.sim.kit import load_kit, load_history  # noqa: E402
from round5.sim.market import TYPES  # noqa: E402

HERE = Path(__file__).resolve().parent


def model(name, rows=(0, 1800)):
    K = load_kit(name); X, _ = load_history(name)
    Y = X[rows[0]:rows[1]]
    gap = Y - K.fair(Y)
    d = np.diff(Y, axis=0)
    # flow model: sd of the per-interval smart-minus-dumb demand (size-weighted) on each base factor, train rows only
    _, q = load_history(name)
    types = TYPES.get(name, {})
    w = np.array([1.0 if types.get(c) == "smart" else (-1.0 if types.get(c) == "dumb" else 0.0) for c in q["customer"]])
    n_iv = q["interval"].max()
    D = np.zeros((n_iv + 2, len(K.base)))
    np.add.at(D, q["interval"], (w * q["side"] * q["qty"])[:, None] * K.W[q["product"]])
    last_iv = rows[1] // 10
    sdD = D[1:last_iv].std(0)
    sdD[sdD <= 0] = 1.0
    return {"ids": K.ids, "sdD": {K.ids[b]: round(float(v), 4) for b, v in zip(K.base, sdD)}, "rules": {p: K.rules_text[p] for p in K.ids if p in K.rules_text},
            "order": [K.ids[i] for i in K.order],
            "gap_sd": {K.ids[i]: round(float(gap[:, i].std()), 5) for i in K.formula},
            "tick_sd": {K.ids[i]: round(float(d[:, i].std()), 5) for i in range(K.n)},
            "phi": 0.93, "types": TYPES.get(name, {})}


def build(out, defaults=None, src=HERE / "r5_core.py"):
    s = Path(src).read_text()
    M = {"r5": model("r5"), "r4": model("r4")}
    s = s.replace("MODEL = {}  # @@MODEL@@ (replaced by build_bot.py)", "MODEL = " + json.dumps(M, separators=(",", ":")))
    for k, v in (defaults or {}).items():
        s, n = re.subn(r"(\b%s=)([^,\)\n]+)" % re.escape(k), lambda m: m.group(1) + repr(v), s, count=1)
        if not n:
            raise SystemExit(f"no constructor parameter {k}")
    Path(out).write_text(s)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "kalp_r5_v1.py"))
    ap.add_argument("--defaults", default="{}")
    a = ap.parse_args()
    print(build(a.out, json.loads(a.defaults)), "written")
