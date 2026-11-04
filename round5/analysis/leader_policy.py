"""Offline 'leader-style' book on the official R4 sessions: bang-bang at the limits on gap reversion + base drift, unhedged.

    python round5/analysis/leader_policy.py

Expected move of product i over the horizon h: alpha_i = (1 - phi^h) * G_i + sum_b W[i, b] * mu_b * h, where G = fair - exchange
(total gap), phi = 0.93 per tick, mu_b = base drift per tick = beta_m * EWMA(price change of b, half-life hl) + beta_f * flow_b,
flow_b = decayed (tau) sum of side x type x quantity x W[product, b] over the published smart / dumb customers' RFQs (visible
from the interval's first row). Every product (bases too: no hedge) is held at +-its limit in the direction of alpha and flips only
when the opposite alpha exceeds flip x fee. Final window: end limits. Trades at the row's exchange price + fee, valued at the
official settlement prices. The leaders' real exchange books on these sessions are ~235k-242k; ours was ~157k.
"""
import csv
import itertools
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "round5" / "analysis"))
import book_backtest as BB  # noqa: E402

F, NB, IDS, N = BB.F, BB.NB, BB.IDS, BB.N
IDX = {k: i for i, k in enumerate(IDS)}
TYPES = {'AU3P': 1, 'WX2F': 1, 'ZE1K': 1, 'CJ4N': -1, 'DQ2W': -1, 'RT3B': -1}


def prepare(s):
    X, iv, settle = BB.load(s)
    T = len(X)
    imp = np.zeros((T, NB))
    for r in csv.DictReader(open(f"{s}/rfq.csv")):
        typ = TYPES.get(r["customer_id"], 0)
        if typ:
            t = (int(r["interval_id"]) - 1) * 10
            if t < T:
                imp[t] += (1 if r["customer_side"] == "BUY" else -1) * typ * float(r["quantity"]) * F["W"][IDX[r["product_id"]]]
    return X, iv, settle, imp


def run(data, h=12., phi=.93, beta_m=0., hl=50., beta_f=0., tau=100., flip=1., gap_w=1.):
    X, iv, settle, imp = data
    T = len(X)
    G = (X[:, :NB] @ F["W"].T + F["c"]) - X
    lam_m = .5 ** (1 / hl); lam_f = np.exp(-1 / tau)
    ema = np.zeros(NB); S = np.zeros(NB); pos = np.zeros(N); sgn = np.zeros(N); cash = 0.; fees = 0.
    closing = iv >= iv.max()
    for t in range(T):
        if t:
            ema = lam_m * ema + (1 - lam_m) * (X[t, :NB] - X[t - 1, :NB])
        S = lam_f * S + imp[t]
        mu = beta_m * ema + beta_f * S
        alpha = gap_w * (1 - phi ** h) * G[t] + F["W"] @ (mu * h)
        thr = flip * BB.FEE
        sgn[alpha > thr] = 1.; sgn[alpha < -thr] = -1.
        lim = BB.LIM_E if closing[t] else BB.LIM_I
        tgt = sgn * lim
        d = tgt - pos
        if d.any():
            cash -= d @ X[t]; fe = np.abs(d) @ BB.FEE; cash -= fe; fees += fe; pos = tgt.copy()
    return cash + pos @ settle, fees


def main():
    ss = [s for s in BB.sessions() if os.path.exists(f"{s}/rfq.csv")]
    data = [prepare(s) for s in ss]
    print(f"{len(data)} official sessions")
    grid = [dict(), dict(flip=0), dict(flip=3), dict(flip=10), dict(h=3), dict(h=50),
            dict(beta_m=.1), dict(beta_m=.3), dict(beta_m=1.), dict(beta_m=.3, hl=200), dict(beta_m=1., hl=200),
            dict(beta_f=1e-5), dict(beta_f=3e-5), dict(beta_f=1e-4), dict(beta_f=3e-4),
            dict(beta_m=.3, beta_f=3e-5), dict(beta_m=.3, beta_f=1e-4), dict(beta_m=1., beta_f=1e-4, hl=200)]
    for kw in grid:
        r = np.array([run(d, **kw) for d in data])
        print(f"  {str(kw):<48} book {r[:, 0].mean():>9,.0f}  fees {r[:, 1].mean():>7,.0f}  min session {r[:, 0].min():>9,.0f}")


if __name__ == "__main__":
    main()
