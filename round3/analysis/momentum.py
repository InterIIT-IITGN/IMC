"""Trend-following on A and B: real history vs the simulator's synthetic prices (is the sim's drift right?).

Per session window (103 rows, state reset at the start, as a fresh live Dealer): signal = EWMA of past tick changes of the
factor (half-life hl ticks, price units), position = clip(k * signal / sd, +-L) re-set every tick (trading only beyond a
band), end of session clipped to the end limit 50. PnL = position x next move - fee x traded units.

    python round3/analysis/momentum.py
"""
import csv
import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round3.sim import r3sim as S  # noqa: E402

D = list(csv.DictReader(open(ROOT / "r3" / "r3_data.csv")))
HIST = {k: np.array([float(r[k]) for r in D]) for k in "AB"}
FEE = 0.01
SD = {"A": 0.318, "B": 0.199}       # per-tick price sd at the start levels (100, 50)


def session_pnl(px, hl=30.0, k=40.0, L=100.0, end_L=50.0, band=5.0, n=S.SETTLE_ROW):
    lam = 0.5 ** (1 / hl)
    tot = 0.0
    for x in "AB":
        p = px[x][: n + 1]
        m, pos = 0.0, 0.0
        for t in range(n):
            if t:
                m = lam * m + (1 - lam) * (p[t] - p[t - 1])
            lim = end_L if t >= S.TICKS * S.INTERVALS else L
            tgt = float(np.clip(k * m / SD[x] , -lim, lim))
            if abs(tgt - pos) > band or abs(pos) > lim:
                tot -= FEE * abs(tgt - pos)
                pos = tgt
            tot += pos * (p[t + 1] - p[t])
    return tot


def stats(a):
    a = np.asarray(a)
    return f"mean {a.mean():+7.1f} sd {a.std(ddof=1):6.1f} t {a.mean() / a.std(ddof=1) * math.sqrt(len(a)):+5.1f} lose {100 * (a < 0).mean():3.0f}%"


def hist_windows(step=100):
    for s in range(0, len(HIST["A"]) - S.SETTLE_ROW - 1, step):
        yield {x: HIST[x][s:] for x in "AB"}


def synth_windows(n=300, seed0=10_000, **kw):
    for i in range(n):
        rows = S.synthetic_rows(seed0 + i, **kw)
        yield {x: np.array([r[x] for r in rows]) for x in "AB"}


def main():
    print("history = 29 disjoint session windows of r3_data.csv (offset 0) and 29 more (offset 50); synth = 300 sessions")
    for hl in (10, 30, 60, 100):
        for k in (40.0,):
            h = [session_pnl(w, hl, k) for w in hist_windows()] + [session_pnl({x: v[50:] for x, v in w.items()}, hl, k)
                                                                     for w in hist_windows()][:-1]
            sy = [session_pnl(w, hl, k) for w in synth_windows()]
            print(f"hl {hl:>3} k {k:>4}: history {stats(h)} | synth {stats(sy)}")
    print("\nsynth drift_mult 0 (random walk) and 0.5, hl 30:")
    for dm in (0.0, 0.5, 1.5):
        print(f"  drift_mult {dm}: {stats([session_pnl(w, 30) for w in synth_windows(drift_mult=dm)])}")


if __name__ == "__main__":
    main()
