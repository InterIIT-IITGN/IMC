"""Offline 'amplify' book on the official R4 sessions (real prices, real settlement): formula products bang-bang at the limit on
the total gap (+ optional base trend through W) with hysteresis k (gap sd units); base products at the limit in the direction of
a slow signal: the formula book's own net base exposure ('same'), the base trend ('mom'), their sum, or the hedge ('hedge').

    python round5/analysis/amplify_policy.py
"""
import itertools, sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import book_backtest as BB  # noqa: E402
F, NB, N, SD = BB.F, BB.NB, BB.N, BB.SD
W = F["W"]; Wf = W[NB:]


def ema_moves(X, hl):
    lam = .5 ** (1 / hl); e = np.zeros((len(X), NB))
    for t in range(1, len(X)): e[t] = lam * e[t - 1] + (1 - lam) * (X[t, :NB] - X[t - 1, :NB])
    return e


def run(data, k=.5, mom_f=0., hl=50, base="flat", kb=.2, wm=1., h=20):
    X, iv, settle, E50 = data
    T = len(X); G = (X[:, :NB] @ W.T + F["c"]) - X
    mom = E50 if hl == 50 else ema_moves(X, hl)
    pos = np.zeros(N); sgn = np.zeros(N); cash = fees = 0.
    closing = iv >= iv.max(); sdm = np.abs(mom).mean(0) + 1e-12
    for t in range(T):
        g = (G[t, NB:] + mom_f * h * (Wf @ mom[t])) / SD[NB:]
        sf = sgn[NB:]; sf[g > k] = 1.; sf[g < -k] = -1.; sgn[NB:] = sf
        lim = BB.LIM_E if closing[t] else BB.LIM_I
        if base != "flat":
            ef = (sgn[NB:] * lim[NB:]) @ Wf
            ef = ef / (np.abs(ef).mean() + 1e-9)
            m = mom[t] / sdm
            sig = {"same": ef, "mom": m, "same+mom": ef + wm * m, "hedge": -ef}[base]
            sb = sgn[:NB]; sb[sig > kb] = 1.; sb[sig < -kb] = -1.; sgn[:NB] = sb
        tgt = sgn * lim
        d = tgt - pos
        if d.any():
            cash -= d @ X[t]; fe = np.abs(d) @ BB.FEE; cash -= fe; fees += fe; pos = tgt
    return cash + pos @ settle, fees


def main():
    data = [(X, iv, st, ema_moves(X, 50)) for X, iv, st in (BB.load(s) for s in BB.sessions())]
    print(f"{len(data)} sessions")
    grid = [dict(k=k, base=b) for k in (.25, .5, .75, 1.) for b in ("flat", "hedge", "same", "mom", "same+mom")]
    grid += [dict(k=.5, base="same", kb=kb) for kb in (0., .5, 1.)]
    grid += [dict(k=.5, mom_f=mf, base=b) for mf in (.1, .3) for b in ("flat", "same", "same+mom")]
    grid += [dict(k=.5, base="mom", hl=hl) for hl in (20, 100, 200)]
    for kw in grid:
        r = np.array([run(d, **kw) for d in data])
        print(f"  {str(kw):<52} book {r[:, 0].mean():>9,.0f}  fees {r[:, 1].mean():>7,.0f}  min {r[:, 0].min():>9,.0f}  "
              f"half1 {r[:len(r)//2, 0].mean():>9,.0f} half2 {r[len(r)//2:, 0].mean():>9,.0f}")


if __name__ == "__main__":
    main()
