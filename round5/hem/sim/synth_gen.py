"""Synthetic Round 4 price history generator, fitted on the TRAIN rows only (0-1800, see splits.py).

What the training history shows, and what the generator reproduces (per product, not pooled):
  P001-P030   independent driftless Gaussian random walks in log price: per-asset tick sd (0.2-0.47 %), zero drift (mean tick
              return / sd has |t| ~ 0.9, as expected for noise), kurtosis 3.0, no volatility clustering (|r| autocorrelation -0.005),
              no return autocorrelation, cross-asset correlation 0.000 +- 0.018, variance ratio ~1.1. Start prices are drawn from
              the training rows.
  P031-P200   exchange price = settlement formula on the legs (rand() terms at their mean) + a gap. The gap is a per-product AR(1)
              (median phi 0.93 per tick, shrunk toward the pooled value) with its own mean and innovation sd (stationary sd 0.02-12).
  settlement  P001-P030 at their last price; P031-P200 by the rules with every rand(lo, hi) drawn uniformly once per session.

    python round5/hem/sim/synth_gen.py validate            # synthetic vs train vs holdout statistics, side by side
    python round5/hem/sim/synth_gen.py csv OUT.csv --seed 3 --ticks 1000     # a synthetic history in r5_data.csv format

validate prints, for each statistic, the training value, the holdout value (never fitted) and the synthetic value (mean over
many paths), so you can see the generator matches the unseen holdout and not just the rows it was fitted to.
"""
import argparse
import csv
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from round5.hem.sim import r5sim as S  # noqa: E402
from round5.hem.sim import splits  # noqa: E402


def generate(seed, ticks=1001, **kw):
    """-> (rows, settle): rows is a (ticks, 200) array of exchange prices P001..P200; settle the 200 settlement values."""
    intervals = max(1, (ticks - splits.TAIL) // splits.TICKS)
    pm = S.SynthPrices(seed, intervals=intervals, **kw)
    X = np.array([[pm._row(i)[p] for p in S.PIDS] for i in range(ticks)])
    return X, np.array([pm.settle(ticks - 1)[p] for p in S.PIDS])


def stats(X):
    """Per-statistic summary of a price history (rows x 200)."""
    B = X[:, :S.NBASE]
    lr = np.diff(np.log(B), axis=0)
    sd = lr.std(0)
    z = lr / sd
    W, c = S.W, S.CVEC
    gap = (X - (B @ W.T + c))[:, S.NBASE:]
    g0 = gap - gap.mean(0)
    phi = np.array([np.corrcoef(g0[1:, j], g0[:-1, j])[0, 1] for j in range(170)])
    C = np.corrcoef(lr.T)
    h = min(100, len(lr) // 4)
    vr = np.array([(np.log(B[h:, i]) - np.log(B[:-h, i])).var() / (h * lr[:, i].var()) for i in range(S.NBASE)])
    return {
        "median tick sd (log)": np.median(sd),
        "tick sd, 10th pct": np.percentile(sd, 10), "tick sd, 90th pct": np.percentile(sd, 90),
        "mean |tick drift| / sd": np.abs(lr.mean(0) / sd).mean(),
        "kurtosis of ticks": (z ** 4).mean(),
        "|r| autocorr lag 1": np.mean([np.corrcoef(np.abs(lr[1:, i]), np.abs(lr[:-1, i]))[0, 1] for i in range(S.NBASE)]),
        "return autocorr lag 1": np.mean([np.corrcoef(lr[1:, i], lr[:-1, i])[0, 1] for i in range(S.NBASE)]),
        "cross-asset corr (sd)": C[np.triu_indices(S.NBASE, 1)].std(),
        "variance ratio h=%d" % h: vr.mean(),
        "gap sd, median": np.median(gap.std(0)), "gap sd, 90th pct": np.percentile(gap.std(0), 90),
        "gap AR(1) phi, median": np.median(phi),
        "gap |mean| / sd": np.abs(gap.mean(0) / gap.std(0)).mean(),
    }


def validate(paths=40, ticks=601):
    X = S.history()
    sets = {"train rows 0-1800": X[splits.TRAIN[0]:splits.TRAIN[1] + 1], "holdout rows 2401-3000": X[splits.HOLDOUT[0]:splits.HOLDOUT[1] + 1]}
    st = {k: stats(v) for k, v in sets.items()}
    syn = [stats(generate(s, ticks)[0]) for s in range(1, paths + 1)]
    names = list(st["train rows 0-1800"])
    print(f"{'statistic':<26}{'train':>11}{'holdout':>11}{'synthetic':>11}{'(sd of paths)':>15}")
    for n in names:
        v = np.array([s[n] for s in syn])
        print(f"{n:<26}{st['train rows 0-1800'][n]:>11.4f}{st['holdout rows 2401-3000'][n]:>11.4f}{v.mean():>11.4f}{v.std():>15.4f}")
    # per-asset check: synthetic tick sd vs train sd and vs holdout sd
    tr = np.diff(np.log(sets["train rows 0-1800"][:, :S.NBASE]), axis=0).std(0)
    ho = np.diff(np.log(sets["holdout rows 2401-3000"][:, :S.NBASE]), axis=0).std(0)
    sy = np.mean([np.diff(np.log(generate(s, ticks)[0][:, :S.NBASE]), axis=0).std(0) for s in range(1, 11)], axis=0)
    print(f"\nper-asset tick sd: corr(synthetic, train) {np.corrcoef(sy, tr)[0, 1]:.3f}, corr(synthetic, holdout) {np.corrcoef(sy, ho)[0, 1]:.3f}; "
          f"mean ratio synthetic/holdout {np.mean(sy / ho):.3f}")
    print(f"start price levels (train rows): {np.percentile(sets['train rows 0-1800'][0, :S.NBASE], [0, 50, 100]).round(1)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("validate", "csv"))
    ap.add_argument("out", nargs="?")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ticks", type=int, default=1001)
    a = ap.parse_args()
    if a.cmd == "validate":
        validate()
        return
    X, _ = generate(a.seed, a.ticks)
    with open(a.out, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["time_s", "round", "price_version"] + S.PIDS)
        for i, row in enumerate(X):
            w.writerow([i * 0.5, 1, i + 1] + [f"{x:.4f}" for x in row])
    print(f"wrote {a.out}: {len(X)} rows, 200 products")


if __name__ == "__main__":
    main()
