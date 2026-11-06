"""Fit the Round 4 synthetic price model to the TRAIN rows (0-1800, see splits.py) of r4/r5_data.csv and write
round5/hem/sim/synth_params.json. Dev and holdout rows are never read by the fit.

    python round5/hem/sim/fit_prices.py

Fitted (all per 0.5 s tick):
  sig      log-return sd of each base product P001-P030 (independent random walks: cross-correlation of returns is 0.000 +- 0.018,
           variance ratio ~1.1 at 100 ticks, so no drift)
  phi      AR(1) persistence of the exchange gap (exchange price minus the settlement formula with rand() at its mean), 0.93
  gap_inn  innovation sd of that gap for each formula product P031-P200 (the gap starts at 0 in the data)
  scale    per-interval (10 ticks) fair-value sd in dollars of every product (formula on legs, rand excluded): the unit in which
           rival edges and (limit mode "vol") customer limit offsets are expressed
  starts   base prices at every 10th data row, so synthetic sessions start from realistic price levels
"""
import csv
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

from round5.hem.sim import r5sim as S  # noqa: E402
from round5.hem.sim import splits  # noqa: E402


def main():
    with open(S.DATA, newline="") as fh:
        rd = csv.reader(fh)
        head = next(rd)
        X = np.array([[float(x) for x in row[3:]] for row in rd])
    X = X[splits.TRAIN[0]:splits.TRAIN[1] + 1]                      # train rows only
    pids = head[3:]
    assert pids == S.PIDS
    B = X[:, :S.NBASE]
    lr = np.diff(np.log(B), axis=0)
    sig = lr.std(0)
    W, c = S.W, S.CVEC
    fair = B @ W.T + c                                           # (T, 200) formula fair, rand at its mean
    gap = X - fair
    g = gap[:, S.NBASE:]
    phi = float(np.median([np.corrcoef(g[1:, j], g[:-1, j])[0, 1] for j in range(g.shape[1])]))
    gap_mu = g.mean(0)
    phi_j = np.array([np.clip(np.corrcoef(g[1:, j], g[:-1, j])[0, 1], 0.5, 0.995) for j in range(g.shape[1])])
    phi_j = 0.5 * phi_j + 0.5 * phi                                # shrink toward the pooled value (170 short series)
    inn = (g[1:] - phi_j * g[:-1]).std(0)
    s_leg = sig * B[0]
    scale = np.sqrt(10.0) * np.sqrt((W ** 2) @ (s_leg ** 2))
    out = {"sig": sig.round(6).tolist(), "phi": round(phi, 4), "phi_j": phi_j.round(4).tolist(), "gap_mu": gap_mu.round(5).tolist(), "gap_inn": inn.round(5).tolist(),
           "fit_rows": list(splits.TRAIN),
           "scale": scale.round(4).tolist(), "starts": B[::10].round(4).tolist()}
    path = HERE / "synth_params.json"
    json.dump(out, open(path, "w"), separators=(",", ":"))
    print(f"wrote {path}: phi {phi:.3f}, median gap_inn {np.median(inn):.4f} (stationary sd {np.median(inn) / np.sqrt(1 - phi ** 2):.3f}),"
          f" scale base median {np.median(scale[:S.NBASE]):.2f}, formula median {np.median(scale[S.NBASE:]):.2f}, max {scale.max():.1f}")


if __name__ == "__main__":
    main()
