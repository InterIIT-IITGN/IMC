"""R6 EDA part 7: how well do the 250 formula products pin down the fair price of the 50 independent legs?

Trading an independent product moves the formula products built on it only slightly (a small hidden fraction), so
if the crowd pushes a leg, the formula products still carry its fair price. Weighted least squares per row:
    screen_f ~= sum_l W[f, l] * leg_l   (W = full expansion of the settlement formulas, in prices)
Reports the error of the formula-implied leg vs the leg's own price (bps), with and without the leg's own screen as an
extra (weak) equation, and robustness when a few formula products carry impact.

    python round6/analysis/eda_formula_fair.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

R6 = Path(__file__).resolve().parents[2] / "r6"
d = pd.read_csv(R6 / "r6_data.csv"); rules = pd.read_csv(R6 / "r6_settlement_rules.csv")
prods = [c for c in d.columns if c.startswith("A")]
col = {p: i for i, p in enumerate(prods)}
P = d[prods].to_numpy()
indep = [p for p in prods if (rules.loc[rules["product"] == p, "settlement"] == "LAST_PRICE").any()]
iix = {p: k for k, p in enumerate(indep)}
form = {}
for _, row in rules.iterrows():
    if row.settlement == "LAST_PRICE":
        continue
    terms = {}
    for x in row.settlement.split("+"):
        x = x.strip()
        w, q = x.split("*") if "*" in x else ("1", x)
        terms[q.strip()] = terms.get(q.strip(), 0) + float(w)
    form[row["product"]] = terms
depth = {}


def dep(p):
    if p not in depth:
        depth[p] = 0 if p not in form else 1 + max(dep(q) for q in form[p])
    return depth[p]


for p in prods:
    dep(p)
n, m = len(prods), len(indep)
W = np.zeros((n, m))
for p in sorted(prods, key=lambda p: depth[p]):
    i = col[p]
    if p not in form:
        W[i, iix[p]] = 1.0
    else:
        for q, w in form[p].items():
            W[i] += w * W[col[q]]
F = [col[p] for p in prods if p in form]
Ii = [col[p] for p in indep]
Wf = W[F]
print("formula products per leg (nonzero exposure): min", int((Wf != 0).sum(0).min()), "median", int(np.median((Wf != 0).sum(0))),
      "max", int((Wf != 0).sum(0).max()))
print("rank of W_formula:", np.linalg.matrix_rank(Wf), "of", m)
gap = np.log(P[:, F] / (P[:, Ii] @ Wf.T))
print("formula gap: sd per product (bps) mean", round(gap.std(0).mean() * 1e4, 2), " mean abs level", round(np.abs(gap.mean(0)).mean() * 1e4, 2))
# weighted LS: equation f weighted by 1 / (price_f * gap_sd_f)
gsd = gap.std(0)
rows = np.arange(0, len(P), 7)
err = []; err_leg_only = []
for r_ in rows:
    w = 1.0 / (P[r_, F] * gsd)
    A = Wf * w[:, None]; b = P[r_, F] * w
    est = np.linalg.lstsq(A, b, rcond=None)[0]
    err.append(np.log(est / P[r_, Ii]))
err = np.array(err)
print(f"formula-implied leg vs the leg: error sd {err.std() * 1e4:.2f} bps (per leg: min {err.std(0).min() * 1e4:.2f}, "
      f"max {err.std(0).max() * 1e4:.2f}); bias {err.mean() * 1e4:+.2f}")
# robustness: 20 random formula products carry a +50 bps impact; Huber-style reweighting (two passes)
rng = np.random.default_rng(0)
err_r = []; err_h = []
for r_ in rows[:200]:
    s = P[r_, F].copy()
    hit = rng.choice(len(F), 20, replace=False); s[hit] *= np.exp(0.005)
    w = 1.0 / (P[r_, F] * gsd)
    est = np.linalg.lstsq(Wf * w[:, None], s * w, rcond=None)[0]
    err_r.append(np.log(est / P[r_, Ii]))
    for _ in range(3):
        res = np.log(s / (Wf @ est)) / gsd
        hw = np.minimum(1.0, 2.0 / np.maximum(np.abs(res), 1e-9))
        est = np.linalg.lstsq(Wf * (w * hw)[:, None], s * w * hw, rcond=None)[0]
    err_h.append(np.log(est / P[r_, Ii]))
print(f"with 20 formula products impacted by 50 bps: plain LS error sd {np.std(err_r) * 1e4:.2f} bps, bias {np.mean(err_r) * 1e4:+.2f}; "
      f"Huber {np.std(err_h) * 1e4:.2f}, bias {np.mean(err_h) * 1e4:+.2f}")
