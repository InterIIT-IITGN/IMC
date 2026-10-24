"""Synthetic Round 2 price data: fit to r2_data.csv, with the parameter uncertainty a single 10-minute sample leaves.

    python round2/sim/synth_data.py fit                       # fitted parameters + block-bootstrap spread
    python round2/sim/synth_data.py check                     # real vs synthetic statistics, per scenario
    python round2/sim/synth_data.py export out/synth --scenario uncertain --sessions 200
                                                              # CSVs in r2_data.csv format (one per session)

Scenarios (r2sim source "synth:<scenario>", e.g. run.py --source synth:stress):
  base       the point fit, as r2sim.synthetic_rows always did
  uncertain  parameters drawn per session from the fit's sampling uncertainty (the honest "what the live
             round could look like if it is the same process"): the C/D/E gap sd is the loose one, because
             an AR(1) with phi = 0.945 leaves only ~30 independent gap observations in 1,200 rows
  stress     uncertain, widened, plus fat tails, vol regime shifts, occasional jumps and drift. Not claimed
             to be likely; a bot that survives it with positive average PnL is robust
  calm       lower vol and tighter gaps (less arb, less inventory risk)
"""
import argparse
import math
from pathlib import Path
import random
import statistics as st
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA = ROOT / "round2" / "data" / "r2_data.csv"
SCENARIOS = ("base", "uncertain", "stress", "calm")


def load_rows(path=DATA):
    import csv
    with open(path, newline="") as fh:
        return [{k: float(r[k]) for k in "ABCDE"} for r in csv.DictReader(fh)]


def fit(rows):
    """Per-update (0.5 s) parameters of the generating process, from a price table."""
    A, B, C, D, E = (np.array([r[k] for r in rows]) for k in "ABCDE")
    rA, rB = np.diff(np.log(A)), np.diff(np.log(B))
    gaps = {"C": C - 2 * A, "D": D - 2 * B, "E": E - C - D}

    def phi_of(g):
        g = g - g.mean()
        return float((g[:-1] * g[1:]).sum() / (g[:-1] ** 2).sum())
    phis = [phi_of(g) for g in gaps.values()]
    return {"sigA": float(rA.std()), "sigB": float(rB.std()), "phi": float(np.mean(phis)),
            "gap_sd": {k: float(g.std()) for k, g in gaps.items()}}


def bootstrap(rows, n=400, block=60, seed=0):
    """Moving-block bootstrap. Returns {param: (mean, sd)}. Returns and gap levels are resampled separately
    (gluing price levels would put a fake jump at every seam)."""
    rng = np.random.default_rng(seed)
    A, B, C, D, E = (np.array([r[k] for r in rows]) for k in "ABCDE")
    rets = {"sigA": np.diff(np.log(A)), "sigB": np.diff(np.log(B))}
    gaps = {"gapC": C - 2 * A, "gapD": D - 2 * B, "gapE": E - C - D}

    def resample(v):
        m = len(v)
        starts = rng.integers(0, m - block, m // block + 1)
        return np.concatenate([v[s:s + block] for s in starts])[:m]

    def phi_of(g):
        g = g - g.mean()
        return float((g[:-1] * g[1:]).sum() / (g[:-1] ** 2).sum())
    out = {k: [] for k in ("sigA", "sigB", "phi", "gapC", "gapD", "gapE")}
    for _ in range(n):
        for k, v in rets.items():
            out[k].append(float(resample(v).std()))
        ph = []
        for k, v in gaps.items():
            g = resample(v)
            out[k].append(float(g.std()))
            ph.append(phi_of(g))
        out["phi"].append(float(np.mean(ph)))
    return {k: (float(np.mean(v)), float(np.std(v))) for k, v in out.items()}


_FIT = {}


def base_fit():
    if "fit" not in _FIT:
        rows = load_rows()
        _FIT["fit"] = fit(rows)
        # relative sampling sd of each parameter, rounded up from `synth_data.py fit` (block bootstrap)
        _FIT["rel"] = {"sig": 0.03, "phi": 0.02, "gap": 0.09}
    return _FIT["fit"], _FIT["rel"]


def scenario_params(scenario, seed):
    """(params for synthetic_rows, extras) for one session. Deterministic in (scenario, seed)."""
    f, rel = base_fit()
    rng = random.Random(f"{scenario}-{seed}")
    ln = lambda s: math.exp(rng.gauss(-0.5 * s * s, s))    # mean-one lognormal
    p = {"sigA": f["sigA"], "sigB": f["sigB"], "phi": f["phi"], "gap_sd": dict(f["gap_sd"])}
    x = {"tail_df": None, "jump_rate": 0.0, "jump_sd": 0.0, "regime": None, "drift": 0.0, "corr": 0.0}
    if scenario == "base":
        return p, x
    widen = 1.0
    if scenario == "stress":
        widen = 2.5
    if scenario == "calm":
        p["sigA"] *= 0.7; p["sigB"] *= 0.7
        for k in p["gap_sd"]:
            p["gap_sd"][k] *= 0.7
        return p, x
    p["sigA"] *= ln(rel["sig"] * widen)
    p["sigB"] *= ln(rel["sig"] * widen)
    p["phi"] = min(0.99, max(0.85, p["phi"] + rng.gauss(0.0, 0.02 * widen)))
    common = ln(rel["gap"] * widen * 0.6)      # gaps share a level shift (an exchange-wide quirk) ...
    for k in p["gap_sd"]:
        p["gap_sd"][k] *= common * ln(rel["gap"] * widen * 0.8)    # ... plus their own
    if scenario == "stress":
        x["tail_df"] = rng.choice([4.0, 6.0, 8.0])
        x["jump_rate"] = rng.choice([0.0, 0.002, 0.005])          # per update; 0.5% = ~1 jump per session
        x["jump_sd"] = rng.choice([2.0, 4.0, 6.0])                # in units of per-update sigma
        x["regime"] = rng.choice([None, (0.5, 3.0), (0.4, 2.0)])  # mid-session vol switch by x3 or x2 (up or down)
        x["drift"] = rng.gauss(0.0, 0.5)                          # per-update drift = drift * sigma / 8
        x["corr"] = rng.choice([0.0, 0.0, 0.3, -0.3])
    return p, x


def _t_scaled(rng, df):
    """Student-t innovation scaled to unit variance."""
    z = rng.gauss(0.0, 1.0)
    chi = sum(rng.gauss(0.0, 1.0) ** 2 for _ in range(int(df)))
    return z / math.sqrt(chi / df) / math.sqrt(df / (df - 2.0))


def synth_session_rows(scenario, seed, n=260):
    """n price rows (0.5 s apart) in the r2_data.csv shape: {A,B,C,D,E}."""
    p, x = scenario_params(scenario, seed)
    rng = random.Random(seed * 1_000_003 + 17)
    phi = p["phi"]
    k = math.sqrt(1 - phi * phi)
    a, b, gc, gd, ge = 100.0, 50.0, 0.0, 0.0, 0.0
    # vol regime: from a random update on, vol is multiplied (calm -> hot or hot -> calm)
    switch_at, switch_mult = None, 1.0
    if x["regime"]:
        switch_at = rng.randrange(n // 4, 3 * n // 4)
        switch_mult = rng.choice([x["regime"][1], 1.0 / x["regime"][1]])
    jump_a = lambda: rng.gauss(0.0, x["jump_sd"]) if rng.random() < x["jump_rate"] else 0.0
    rows = []
    for i in range(n):
        if i:
            vm = switch_mult if (switch_at is not None and i >= switch_at) else 1.0
            if x["tail_df"]:
                za, zb = _t_scaled(rng, x["tail_df"]), _t_scaled(rng, x["tail_df"])
            else:
                za, zb = rng.gauss(0.0, 1.0), rng.gauss(0.0, 1.0)
            zb = x["corr"] * za + math.sqrt(1 - x["corr"] ** 2) * zb
            a *= math.exp(p["sigA"] * vm * (za + jump_a()) + x["drift"] * p["sigA"] / 8.0)
            b *= math.exp(p["sigB"] * vm * (zb + jump_a()) + x["drift"] * p["sigB"] / 8.0)
            gc = phi * gc + rng.gauss(0.0, p["gap_sd"]["C"] * k)
            gd = phi * gd + rng.gauss(0.0, p["gap_sd"]["D"] * k)
            ge = phi * ge + rng.gauss(0.0, p["gap_sd"]["E"] * k)
        c, d = 2 * a + gc, 2 * b + gd
        rows.append({"A": a, "B": b, "C": c, "D": d, "E": c + d + ge})
    return rows


# ----------------------------------------------------------------------------------------------
def summary(rows):
    """Statistics used to compare real and synthetic paths."""
    f = fit(rows)
    A, B = np.array([r["A"] for r in rows]), np.array([r["B"] for r in rows])
    rA, rB = np.diff(np.log(A)), np.diff(np.log(B))
    kurt = lambda v: float(((v - v.mean()) ** 4).mean() / v.var() ** 2)
    return {"sigA": f["sigA"], "sigB": f["sigB"], "phi": f["phi"], "gapC": f["gap_sd"]["C"],
            "gapD": f["gap_sd"]["D"], "gapE": f["gap_sd"]["E"], "kurtA": kurt(rA), "kurtB": kurt(rB),
            "maxdrawA%": float(100 * np.max(np.abs(A / A[0] - 1))), "maxdrawB%": float(100 * np.max(np.abs(B / B[0] - 1)))}


def write_csv(rows, path, session):
    with open(path, "w", newline="") as fh:
        fh.write("time_s,round,price_version,A,B,C,D,E\n")
        for i, r in enumerate(rows):
            fh.write(f"{i * 0.5},{session},{i + 1}," + ",".join(f"{r[k]:.4f}" for k in "ABCDE") + "\n")


def cmd_fit(_):
    rows = load_rows()
    f = fit(rows)
    bs = bootstrap(rows)
    print(f"rows {len(rows)}  (0.5 s per update)")
    print(f"fit: sigA {f['sigA']:.5f}  sigB {f['sigB']:.5f}  phi {f['phi']:.4f}  gap_sd {f['gap_sd']}")
    print("block-bootstrap mean and sd, and relative sd:")
    for k, (m, s) in bs.items():
        print(f"  {k:<5} {m:.5f} +- {s:.5f}   ({100 * s / m:.1f}%)")


def cmd_check(a):
    real = summary(load_rows())
    print(f"{'':<10}" + "".join(f"{k:>11}" for k in real))
    print(f"{'REAL':<10}" + "".join(f"{v:>11.4f}" for v in real.values()))
    for sc in SCENARIOS:
        per = [summary(synth_session_rows(sc, s, n=1201)) for s in range(a.n)]
        mean = {k: st.mean(p[k] for p in per) for k in real}
        sd = {k: st.pstdev([p[k] for p in per]) for k in real}
        print(f"{sc:<10}" + "".join(f"{mean[k]:>11.4f}" for k in real))
        print(f"{'  (sd)':<10}" + "".join(f"{sd[k]:>11.4f}" for k in real))
        inside = sum(1 for k in ("sigA", "sigB", "phi", "gapC", "gapD", "gapE")
                     if abs(real[k] - mean[k]) <= 2 * max(sd[k], 1e-12))
        print(f"{'':<10}real within 2 sd of {inside}/6 parameters")


def cmd_export(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for s in range(a.sessions):
        write_csv(synth_session_rows(a.scenario, a.seed0 + s, n=a.rows), out / f"synth_{a.scenario}_{a.seed0 + s:05d}.csv", s + 1)
    print(f"wrote {a.sessions} files to {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fit").set_defaults(fn=cmd_fit)
    c = sub.add_parser("check"); c.add_argument("--n", type=int, default=60); c.set_defaults(fn=cmd_check)
    e = sub.add_parser("export"); e.add_argument("out"); e.add_argument("--scenario", default="uncertain", choices=SCENARIOS)
    e.add_argument("--sessions", type=int, default=100); e.add_argument("--seed0", type=int, default=1)
    e.add_argument("--rows", type=int, default=260); e.set_defaults(fn=cmd_export)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
