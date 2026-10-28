"""Fit the Round 3 synthetic price model to r3_data.csv: A, B log-returns = OU drift + white noise; C = A + B + AR(1) gap.
Prints the SYNTH constants used in r3sim.py. Run: python round3/sim/fit_prices.py"""
import csv
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
D = list(csv.DictReader(open(ROOT / "r3" / "r3_data.csv")))
P = {k: np.array([float(r[k]) for r in D]) for k in "ABC"}
HS = (2, 5, 10, 20, 50, 100, 200)


def vr(x):
    v1 = np.diff(x).var()
    return np.array([(x[h:] - x[:-h]).var() / (h * v1) for h in HS]), v1


def model_vr(q, rho):
    """VR(h) for returns = drift (variance share q, per-tick autocorr rho^k) + white noise."""
    out = []
    for h in HS:
        k = np.arange(1, h)
        out.append(1 + 2 * q * np.sum((1 - k / h) * rho ** k))
    return np.array(out)


emp = {k: vr(np.log(P[k])) for k in "AB"}
target = (emp["A"][0] + emp["B"][0]) / 2
best = min(((np.sum((np.log(model_vr(q, rho)) - np.log(target)) ** 2), q, rho)
            for q in np.linspace(0.005, 0.12, 116) for rho in np.linspace(0.9, 0.999, 100)))
_, q, rho = best
print("target VR", np.round(target, 2)); print("fit    VR", np.round(model_vr(q, rho), 2), f"q={q:.4f} rho={rho:.4f}")
gap = P["C"] - P["A"] - P["B"]
phi = float(np.corrcoef(gap[:-1], gap[1:])[0, 1])
print(f"sigA(total per-tick log sd)={emp['A'][1] ** .5:.5f} sigB={emp['B'][1] ** .5:.5f}")
print(f"gap: mean={gap.mean():.4f} sd={gap.std():.4f} phi={phi:.4f}")
