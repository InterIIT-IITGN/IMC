"""Is there a persistent per-session gap offset (the session's rand() draw priced into the exchange)? Does the leaders' rule
trade the gap net of its running level? Offline bang-bang book on the demeaned gap.

    python round5/analysis/gap_offset.py
"""
import csv, os, sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import book_backtest as BB  # noqa: E402
import leader_book as LB  # noqa: E402
F, NB, N, SD, W = BB.F, BB.NB, BB.N, BB.SD, BB.F["W"]


def runmean(G, mode, hl):
    if mode == "none": return np.zeros_like(G)
    out = np.zeros_like(G); acc = np.zeros(G.shape[1])
    if mode == "cum":
        c = np.cumsum(G, 0); n = np.arange(1, len(G) + 1)[:, None]
        return np.vstack([np.zeros((1, G.shape[1])), (c / n)[:-1]])
    lam = .5 ** (1 / hl)
    for t in range(len(G)):
        out[t] = acc; acc = lam * acc + (1 - lam) * G[t]
    return out


def book(X, iv, st, alpha, k):
    pos = np.zeros(N); sgn = np.zeros(N); cash = fees = 0.; closing = iv >= iv.max()
    for t in range(len(X)):
        g = alpha[t, NB:] / SD[NB:]
        sf = sgn[NB:]; sf[g > k] = 1.; sf[g < -k] = -1.; sgn[NB:] = sf
        tgt = sgn * (BB.LIM_E if closing[t] else BB.LIM_I); d = tgt - pos
        if d.any(): cash -= d @ X[t]; fe = np.abs(d) @ BB.FEE; cash -= fe; fees += fe; pos = tgt
    return cash + pos @ st, fees


def main():
    ss = BB.sessions(); data = [BB.load(s) for s in ss]
    # 1. offset vs the rand part of settlement
    cs = []
    for X, iv, st in data:
        G = (X[:, :NB] @ W.T + F["c"]) - X
        randpart = st - (X[-1, :NB] @ W.T + F["c"])
        cs.append(np.corrcoef(G[:, NB:].mean(0), randpart[NB:])[0, 1])
    print(f"corr(session-mean gap, settlement rand part) per session: mean {np.mean(cs):+.3f}  min {np.min(cs):+.3f}")
    G0 = [(X[:, :NB] @ W.T + F["c"]) - X for X, _, _ in data]
    sd_mean = np.std([g[:, NB:].mean(0) for g in G0], 0); print(f"cross-session sd of the session-mean gap / within-session gap sd: {np.median(sd_mean / SD[NB:]):.2f}")
    # 2. leaders' agreement with demeaned gaps
    for team in ("7669", "3089"):
        ag = {}
        for s in LB.sessions()[:8]:
            X, pos, _, _ = LB.load(s, team); G = (X[:, :NB] @ W.T + F["c"]) - X
            for mode, hl in (("none", 0), ("cum", 0), ("ewma", 100), ("ewma", 300)):
                a = G - runmean(G, mode, hl); P = pos[100:-20, NB:]; A_ = a[100:-20, NB:]; ok = P != 0
                ag.setdefault(f"{mode}{hl or ''}", []).append(np.mean(np.sign(P[ok]) == np.sign(A_[ok])))
        print(f"team {team} agreement: " + ", ".join(f"{k} {np.mean(v):.3f}" for k, v in ag.items()))
    # 3. books
    for mode, hl in (("none", 0), ("cum", 0), ("ewma", 100), ("ewma", 300), ("ewma", 1000)):
        for k in (.25, .5):
            r = np.array([book(X, iv, st, G - runmean(G, mode, hl), k) for (X, iv, st), G in zip(data, G0)])
            print(f"  demean {mode}{hl or '':<5} k {k}: book {r[:, 0].mean():>9,.0f}  fees {r[:, 1].mean():>7,.0f}  min {r[:, 0].min():>9,.0f}")


if __name__ == "__main__":
    main()
