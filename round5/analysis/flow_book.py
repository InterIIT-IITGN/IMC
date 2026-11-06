"""Offline book on the official R4 sessions: formula products bang-bang on gap + trend + typed informed flow (both through W),
hysteresis k sd; bases bang-bang on trend + flow. Grid over the flow weight.

    python round5/analysis/flow_book.py
"""
import sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import book_backtest as BB  # noqa: E402
import leader_policy as LP  # noqa: E402
import rfq_demand as RD  # noqa: E402
F, NB, N, SD, W = BB.F, BB.NB, BB.N, BB.SD, BB.F["W"]


def run(d, k=.5, bm=.1, hl=50, bf=0., tau=100, h=20, base=True, kb=.5):
    X, iv, st, imp = d; T = len(X); G = (X[:, :NB] @ W.T + F["c"]) - X
    lam = .5 ** (1 / hl); ema = np.zeros(NB); S = np.zeros(NB); dec = np.exp(-1 / tau)
    pos = np.zeros(N); sgn = np.zeros(N); cash = fees = 0.; closing = iv >= iv.max()
    sdb = np.diff(X[:200, :NB], axis=0).std(0) + 1e-9
    for t in range(T):
        if t: ema = lam * ema + (1 - lam) * (X[t, :NB] - X[t - 1, :NB])
        S = dec * S + imp[t]
        mu = bm * ema + bf * S                         # expected base drift per tick
        a = G[t] + W @ (mu * h)
        g = a[NB:] / SD[NB:]; sf = sgn[NB:]; sf[g > k] = 1.; sf[g < -k] = -1.; sgn[NB:] = sf
        if base:
            gb = mu * h / sdb; sb = sgn[:NB]; sb[gb > kb] = 1.; sb[gb < -kb] = -1.; sgn[:NB] = sb
        tgt = sgn * (BB.LIM_E if closing[t] else BB.LIM_I); dd = tgt - pos
        if dd.any(): cash -= dd @ X[t]; fe = np.abs(dd) @ BB.FEE; cash -= fe; fees += fe; pos = tgt
    return cash + pos @ st, fees


def main():
    data = [LP.prepare(s) for s in BB.sessions() if __import__("os").path.exists(f"{s}/rfq.csv")]
    print(f"{len(data)} sessions (with rfq)")
    grid = [dict(bm=0), dict(), dict(base=False)]
    grid += [dict(bf=bf) for bf in (1e-5, 3e-5, 1e-4, 3e-4, 1e-3)]
    grid += [dict(bf=bf, tau=tau) for bf in (3e-5, 1e-4, 3e-4) for tau in (30, 300)]
    grid += [dict(bf=1e-4, k=k) for k in (.25, .75)] + [dict(bf=1e-4, h=h) for h in (10, 50)]
    for kw in grid:
        r = np.array([run(d, **kw) for d in data])
        print(f"  {str(kw):<34} book {r[:, 0].mean():>9,.0f}  fees {r[:, 1].mean():>7,.0f}  min {r[:, 0].min():>9,.0f}  "
              f"half1 {r[:len(r)//2, 0].mean():>9,.0f}  half2 {r[len(r)//2:, 0].mean():>9,.0f}")


if __name__ == "__main__":
    main()
