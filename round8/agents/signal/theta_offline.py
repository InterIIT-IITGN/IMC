"""Offline: how fast can a session tell informed customers from uninformed ones? (no bots, r8train generator only)

Model: every customer's accuracy is x_c = 0.5 + theta x d_c, d_c = (train roster x_c) - 0.5. theta = 1 is the kit
(acc_mult 1), 0.5 half-informed, 0 uninformed, -1 reversed (smart and dumb swapped). The pooled estimate after the
RFQs of n intervals have been scored (each RFQ against the sign of its product's fair move over `horizon` intervals):

    theta_hat = sum_c d_c (hits_c - n_c / 2) / sum_c d_c^2 n_c

Its sampling variance with independent RFQs would be 0.25 / sum_c d_c^2 n_c; RFQs of one interval share leg moves, so
the real variance is `infl` times that. This prints, per scenario, the mean and sd of theta_hat across sessions at a
few interval counts and the measured inflation factor.

    .venv-r4/bin/python round8/agents/signal/theta_offline.py --sessions 40
"""
import argparse
import copy
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from round6.sim import run as R  # noqa: E402
from round6.sim.market6 import synth_session, TICKS  # noqa: E402

H = 6


def sessions(scen, n_int, seeds):
    K, _ = R.kit("r8")
    Kt = copy.copy(K); Kt.name = "r8train"
    roster = json.loads((ROOT / "round8" / "constants_r8.json").read_text())["roster_train_h6"]
    acc_mult = {"inf": 1.0, "half": 0.5, "uninf": 0.0, "rev": 1.0}[scen]
    true_roster = {c: 1.0 - x for c, x in roster.items()} if scen == "rev" else roster
    for seed in seeds:
        S = synth_session(Kt, n_int, seed, roster=true_roster, horizon=H, rfq_max=K.rfq_max, n_events=9,
                          event_mean=(0.5, 1.5), event_window=10, event_informed=False, acc_mult=acc_mult)
        yield K, S, roster


def run(scen, n_int, seeds, checkpoints, lag):
    """lag = 0: score against the fair at the RFQ's own interval open (what the bot does now);
    lag = 1: against the open of the interval BEFORE (no dealer can have traded on the RFQs yet)."""
    out = {c: [] for c in checkpoints}
    raw = {c: [] for c in checkpoints}
    for K, S, roster in sessions(scen, n_int, seeds):
        ids = list(roster)
        d = np.array([roster[c] - 0.5 for c in ids])
        cix = {c: j for j, c in enumerate(ids)}
        hits = np.zeros(len(ids)); cnt = np.zeros(len(ids))
        for k in range(1, n_int - H + 1):
            orders = S.orders.get(k) or []
            if orders:
                r_open = TICKS * (k - 1)
                r0 = max(0, r_open - TICKS * lag)
                r1 = r_open + TICKS * H
                pi = np.array([K.idx[o["product_id"]] for o in orders])
                ci = np.array([cix[o["customer_id"]] for o in orders])
                sd = np.array([1.0 if o["side"] == "BUY" else -1.0 for o in orders])
                mv = S.fair[r1, pi] - S.fair[r0, pi]
                right = (sd * mv > 0).astype(float)
                hits += np.bincount(ci, weights=right, minlength=len(ids))
                cnt += np.bincount(ci, minlength=len(ids))
            scored = k                       # RFQs of intervals 1..k are scored once interval k + H opens
            if scored in out:
                num = float(d @ (hits - 0.5 * cnt)); den = float((d * d) @ cnt)
                out[scored].append(num / den)
                raw[scored].append((num, den))
    return out, raw


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", type=int, default=30)
    ap.add_argument("--intervals", type=int, default=300)
    ap.add_argument("--seed", type=int, default=71000)
    ap.add_argument("--lag", type=int, default=0)
    a = ap.parse_args()
    cps = [10, 20, 30, 50, 75, 100, 150, 200, 290]
    seeds = list(range(a.seed, a.seed + a.sessions))
    for scen in ("inf", "half", "uninf", "rev"):
        out, raw = run(scen, a.intervals, seeds, cps, a.lag)
        line = []
        for c in cps:
            v = np.array(out[c])
            if not len(v):
                continue
            den = np.mean([r[1] for r in raw[c]])
            infl = v.var(ddof=1) / (0.25 / den)
            line.append(f"n={c}: {v.mean():+.2f}+-{v.std(ddof=1):.2f} (infl {infl:.1f})")
        print(f"{scen:6s} lag {a.lag} | " + " | ".join(line), flush=True)


if __name__ == "__main__":
    main()


def mixture_traj(num, den, pi, tau1=0.133, mu2=0.0, tau2=1.0, dil=1.0):
    """theta_eff after each interval from cumulative (num, den), as signal_bot._theta_update."""
    import math
    prec = 4.0 * den * dil * dil
    if prec <= 0:
        return 1.0
    th = num / (den * dil)
    v1 = tau1 ** 2 + 1 / prec; v2 = tau2 ** 2 + 1 / prec
    lm1 = -0.5 * math.log(v1) - (th - 1) ** 2 / (2 * v1)
    lm2 = -0.5 * math.log(v2) - (th - mu2) ** 2 / (2 * v2)
    z = math.log((1 - pi) / pi) + lm2 - lm1
    w2 = 1 / (1 + math.exp(-z)) if z > -700 else 0.0
    m2 = (mu2 / tau2 ** 2 + prec * th) / (1 / tau2 ** 2 + prec)
    return (1 - w2) + w2 * m2


def mixture_report(n_sessions=60, n_int=300, seed=71000, lag=0, pis=(0.95, 0.9, 0.8, 0.6)):
    dil = 1.0 if lag == 0 else 0.753
    seeds = list(range(seed, seed + n_sessions))
    for scen in ("inf", "half", "uninf", "rev"):
        traj = {p: [] for p in pis}
        for K, S, roster in sessions(scen, n_int, seeds):
            ids = list(roster); d = np.array([roster[c] - 0.5 for c in ids]); cix = {c: j for j, c in enumerate(ids)}
            num = den = 0.0
            tr = {p: np.ones(n_int + 1) for p in pis}
            for k in range(1, n_int + 1):
                kk = k - H                          # RFQs of interval kk are scored when interval k opens
                orders = S.orders.get(kk) or [] if kk >= 1 else []
                if orders:
                    r_open = TICKS * (kk - 1); r0 = max(0, r_open - TICKS * lag); r1 = r_open + TICKS * H
                    pi_ = np.array([K.idx[o["product_id"]] for o in orders])
                    ci = np.array([cix[o["customer_id"]] for o in orders])
                    sd = np.array([1.0 if o["side"] == "BUY" else -1.0 for o in orders])
                    right = (sd * (S.fair[r1, pi_] - S.fair[r0, pi_]) > 0).astype(float)
                    num += float(d[ci] @ (right - 0.5)); den += float(d[ci] @ d[ci])
                for p in pis:
                    tr[p][k] = mixture_traj(num, den, p, dil=dil)
            for p in pis:
                traj[p].append(tr[p])
        out = []
        for p in pis:
            T = np.array(traj[p])                   # sessions x (n_int + 1)
            seg = lambda a, b: T[:, a:b].mean()
            out.append(f"pi {p}: 1-15 {seg(1, 16):.2f} 16-30 {seg(16, 31):.2f} 31-60 {seg(31, 61):.2f} "
                       f"61+ {seg(61, n_int + 1):.2f} mse1 {((T[:, 1:] - 1) ** 2).mean():.4f} min {T.min():.2f}")
        print(f"{scen:6s} lag {lag} | " + " | ".join(out), flush=True)


if __name__ == "__main__" and "--mix" in sys.argv:
    pass
