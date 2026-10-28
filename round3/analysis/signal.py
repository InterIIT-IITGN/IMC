"""Is the informed customers' flow a tradeable drift signal? Tests on the real history (r3_data.csv + r3_rfqs.csv).

Signal per interval k and factor X in {A, B}: net signed count of RFQs from a set of ids on products touching X
(A or C for factor A; B or C for factor B), BUY = +1. Target: the factor's move from the match row of interval k
(row 10k - 1) to h ticks later. Reported:
  1. per-interval regression t-stats (Newey-West, overlapping targets) for the fitted set and for each id alone
  2. cross-validated id selection: pick the ids on one half of the history, test the pooled signal on the other half
  3. a trading backtest on the real path: hold pos = clip(k * EWMA(signal)) units of A and B, PnL per 10-interval block
     (a block = one session-length window), split by half
  4. flow vs the PAST move (does the informed side follow a visible trend, or lead the price?)
  5. per-session backtests with the state reset at each session start: flow, momentum, both

    python round3/analysis/signal.py
"""
import csv
import math

import numpy as np

D = list(csv.DictReader(open("r3/r3_data.csv")))
P = {k: np.array([float(r[k]) for r in D]) for k in "ABC"}
R = list(csv.DictReader(open("r3/r3_rfqs.csv")))
IDS = sorted({r["customer_id"] for r in R})
NI = 300
FIT = ("FK5S", "H3VN", "MR8Y")
TOUCH = {"A": ("A", "C"), "B": ("B", "C")}


def flow(ids, weight="count"):
    """{X: array[NI]} net signed flow per interval (index k-1 for interval k)."""
    out = {x: np.zeros(NI) for x in "AB"}
    for r in R:
        if r["customer_id"] not in ids:
            continue
        s = 1 if r["side"] == "BUY" else -1
        w = float(r["quantity"]) if weight == "qty" else 1.0
        k = int(r["interval_id"]) - 1
        for x in "AB":
            if r["product_id"] in TOUCH[x]:
                out[x][k] += s * w
    return out


def target(x, h):
    i0 = np.arange(NI) * 10 + 9
    i1 = np.minimum(i0 + h, len(P[x]) - 1)
    return P[x][i1] - P[x][i0], i0 + h < len(P[x])


def nw_t(xv, yv, lag):
    """slope t-stat of y on x (no intercept, signal is mean ~0) with Newey-West errors."""
    b = (xv @ yv) / (xv @ xv)
    u = xv * (yv - b * xv)
    s = u @ u
    for L in range(1, lag + 1):
        s += 2 * (1 - L / (lag + 1)) * (u[L:] @ u[:-L])
    return b, b / (math.sqrt(max(s, 1e-12)) / (xv @ xv))


def ewma(a, lam):
    o, m = np.zeros_like(a), 0.0
    for i, v in enumerate(a):
        m = lam * m + v
        o[i] = m
    return o


def tstat(ids, h, sl=slice(None), lam=0.0):
    xs, ys = [], []
    f = flow(ids)
    for x in "AB":
        y, ok = target(x, h)
        s = ewma(f[x], lam) if lam else f[x]
        xs.append(s[sl][ok[sl]]); ys.append(y[sl][ok[sl]])
    xv, yv = np.concatenate(xs), np.concatenate(ys)
    return nw_t(xv, yv, max(1, h // 10))


def main():
    hs = (10, 30, 50, 100, 150)
    print("1) pooled-flow regression t (Newey-West), A and B stacked; rows = id sets")
    print(f"{'set':<22}" + "".join(f"h={h:<6}" for h in hs))
    for name, ids in [("fitted 3", FIT), ("all 12", IDS), ("other 9", [c for c in IDS if c not in FIT])] + [(c, (c,)) for c in IDS]:
        print(f"{name:<22}" + "".join(f"{tstat(ids, h)[1]:+6.1f} " for h in hs))

    print("\n2) cross-validated selection: ids with t > thr on one half, pooled signal tested on the other half (h=50, 100)")
    halves = {"first": slice(0, 150), "second": slice(150, 300)}
    for thr in (1.0, 1.5):
        for fit_on, test_on in (("first", "second"), ("second", "first")):
            for h in (50, 100):
                chosen = [c for c in IDS if tstat((c,), h, halves[fit_on])[1] > thr]
                t = tstat(chosen, h, halves[test_on])[1] if chosen else float("nan")
                tf = tstat(FIT, h, halves[test_on])[1]
                print(f"  thr {thr} fit {fit_on:<6} h={h:<4} chosen {','.join(chosen):<30} test t {t:+.1f}   (fitted-3 on that half {tf:+.1f})")

    print("\n3) trading backtest on the real path: pos_X = clip(k * EWMA_lam(flow_X), +-L), marked tick by tick, no fees")
    for lam in (0.0, 0.7, 0.9):
        for L in (50,):
            f = flow(FIT)
            pnl_blocks = []
            for b in range(30):
                tot = 0.0
                for x in "AB":
                    s = ewma(f[x], lam) if lam else f[x]
                    for k in range(b * 10, b * 10 + 10):
                        pos = float(np.clip(10 * s[k], -L, L))     # position held from the match of interval k+1 for 10 ticks
                        i0 = k * 10 + 9
                        i1 = min(i0 + 10, len(P[x]) - 1)
                        tot += pos * (P[x][i1] - P[x][i0])
                pnl_blocks.append(tot)
            a = np.array(pnl_blocks)
            print(f"  lam {lam} L {L}: per block mean {a.mean():+7.1f} sd {a.std(ddof=1):6.1f} t {a.mean() / a.std(ddof=1) * math.sqrt(len(a)):+.1f}"
                  f"  halves {a[:15].mean():+6.1f} / {a[15:].mean():+6.1f}  losing blocks {int((a < 0).sum())}/30")


def lead_lag():
    """Does informed flow follow PAST moves (they know a persistent drift) or only lead future ones (impact)?"""
    f = flow(FIT)
    print("\n4) flow vs past move over h ticks ending at the interval start (t, NW): positive = flow follows the trend")
    for h in (10, 30, 50, 100):
        xs, ys = [], []
        for x in "AB":
            i0 = np.arange(NI) * 10
            ok = i0 - h >= 0
            ys.append((P[x][i0] - P[x][np.maximum(i0 - h, 0)])[ok]); xs.append(f[x][ok])
        print(f"  h={h:<4} t {nw_t(np.concatenate(xs), np.concatenate(ys), max(1, h // 10))[1]:+.1f}")


def session_backtest(signal="flow", lam=0.9, k=10.0, L=50, mom_lam=0.9, ids=FIT, start=0):
    """Per 10-interval block, state reset at the block start (as a fresh live session). Position set at the start of
    interval j from information up to then, held to the start of interval j+1; the last interval holds to the block end."""
    f = flow(ids)
    out = []
    for b in range(start, 300 - 9, 10):
        tot = 0.0
        for x in "AB":
            m = mm = 0.0
            for j in range(b, b + 10):
                r0 = j * 10                         # row at the start of interval j+1 (RFQs visible now)
                if signal in ("flow", "both"):
                    m = lam * m + f[x][j]
                if signal in ("mom", "both") and j > b:
                    mm = mom_lam * mm + (P[x][r0] - P[x][r0 - 10])
                s = (k * m if signal != "mom" else 0.0) + (k * 3 * mm if signal != "flow" else 0.0)
                pos = float(np.clip(s, -L, L))
                tot += pos * (P[x][min(r0 + 10, len(P[x]) - 1)] - P[x][r0])
        out.append(tot)
    return np.array(out)


def backtests():
    print("\n5) per-session backtest with reset (30 blocks), no fees; mean / sd / t / losing blocks / halves")
    for name, kw in [("flow lam .9", {}), ("flow lam .7", {"lam": 0.7}), ("flow lam 1", {"lam": 1.0}),
                     ("flow all12", {"ids": IDS}), ("momentum", {"signal": "mom"}),
                     ("flow+mom", {"signal": "both"}), ("flow lam .9 offset5", {"start": 5})]:
        a = session_backtest(**kw)
        print(f"  {name:<20} {a.mean():+7.1f} {a.std(ddof=1):6.1f} t {a.mean() / a.std(ddof=1) * math.sqrt(len(a)):+.1f}"
              f"  lose {int((a < 0).sum())}/{len(a)}  halves {a[:len(a)//2].mean():+6.1f}/{a[len(a)//2:].mean():+6.1f}")


if __name__ == "__main__":
    main()
    lead_lag()
    backtests()
