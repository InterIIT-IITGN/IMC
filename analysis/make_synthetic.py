"""Synthetic price histories from the model fitted by analyze_data.py (A random walk, B = 2A + g,
g AR(1)), for independent-path confirmation.  Variants stress the assumptions:
  base     : sigma_A 0.32/update, phi 0.94, sigma_eps 0.036 (fitted)
  fat      : Student-t(4) shocks with the same std
  slow     : phi 0.97 (gap persists longer), same stationary std
  fast     : phi 0.85, same stationary std
  vol2     : sigma_A doubled, gap unchanged
Each file holds 40 non-overlapping 124-row session windows (rows 0, 124, ...).
Usage: python analysis/make_synthetic.py  -> data/synth_<variant>.csv
"""
import csv, math, random
from pathlib import Path

VARIANTS = {"base": dict(sa=0.32, phi=0.94, se=0.036, t=None),
            "fat": dict(sa=0.32, phi=0.94, se=0.036, t=4),
            "slow": dict(sa=0.32, phi=0.97, se=0.036 * math.sqrt((1 - 0.97 ** 2) / (1 - 0.94 ** 2)), t=None),
            "fast": dict(sa=0.32, phi=0.85, se=0.036 * math.sqrt((1 - 0.85 ** 2) / (1 - 0.94 ** 2)), t=None),
            "vol2": dict(sa=0.64, phi=0.94, se=0.036, t=None)}


def shock(rng, t):
    if t is None:
        return rng.gauss(0, 1)
    z = rng.gauss(0, 1)
    chi = sum(rng.gauss(0, 1) ** 2 for _ in range(t))
    return z / math.sqrt(chi / t) / math.sqrt(t / (t - 2))


def make(name, v, n_windows=40, seed=1000):
    rng = random.Random(seed + hash(name) % 1000)
    rows, step = [], 0
    for w in range(n_windows):
        A = 100.0
        g = rng.gauss(0, v["se"] / math.sqrt(1 - v["phi"] ** 2))
        for i in range(124):
            if i:
                A += v["sa"] * shock(rng, v["t"])
                g = v["phi"] * g + v["se"] * shock(rng, v["t"])
            A = max(A, 1.0)
            rows.append((step * 0.5, step // 10 + 1, step + 1, round(A, 4), round(2 * A + g, 4)))
            step += 1
    path = Path("data") / f"synth_{name}.csv"
    with open(path, "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["time_s", "round", "price_version", "A", "B"])
        wr.writerows(rows)
    return path


if __name__ == "__main__":
    for k, v in VARIANTS.items():
        print(make(k, v))
