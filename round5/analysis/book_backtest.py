"""Backtest a bang-bang gap book on the OFFICIAL R4 sessions (real exchange prices, real settlement prices incl. rand draws).

    python round5/analysis/book_backtest.py                # grid over the hysteresis threshold and hedging
    python round5/analysis/book_backtest.py --k 0.5

Book: every formula product at +-its interval limit in the direction of the total gap g = fair - exchange (fair = resolved
formula on the base prices, rand at its mean); it flips only when g crosses the other side by k x sd(g) (hysteresis; sd
fitted on the R4 training rows). Base products hold the hedge of the formula book's base exposure (-W' pos), clipped to their
limit ("hedge"), or stay flat ("nohedge"). In the final window (the rows after the last match) every position moves to its
end-of-session limit, same sign. Trades execute at the exchange price of that row plus the fee; positions are valued at the
official settlement price. No customers, no rivals: this is the exchange book alone, which in R4 has no price impact.
The official per-team book (exchange trades held to settlement, before fees) is printed for comparison.
"""
import argparse
import collections
import csv
import glob
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "round5")); sys.path.insert(0, str(ROOT))
from formulas import compile_rules  # noqa: E402
from r4.r4_exchange import PRODUCT_SPECS as SP  # noqa: E402

F = compile_rules(rnd="r4"); IDS = F["ids"]; NB = len(F["roots"]); N = len(IDS)
LIM_I = np.array([SP[k]["interval_max_long"] for k in IDS], float)
LIM_E = np.array([SP[k]["max_long"] for k in IDS], float)
FEE = np.array([SP[k]["fee_per_unit"] for k in IDS], float)
D = ROOT / "r4" / "official" / "sessions"
TRAIN = np.array([[float(r[k]) for k in IDS] for r in list(csv.DictReader(open(ROOT / "r4" / "r4_data.csv")))[:1801]])
SD = ((TRAIN[:, :NB] @ F["W"].T + F["c"]) - TRAIN).std(0) + 1e-9


def sessions():
    out = []
    for s in sorted(glob.glob(str(D / "session_*"))):
        if os.path.exists(f"{s}/exchange_prices.csv") and os.path.exists(f"{s}/settlement_value.csv"):
            out.append(s)
    return out


def load(s):
    px = list(csv.DictReader(open(f"{s}/exchange_prices.csv")))
    X = np.array([[float(r[k]) for k in IDS] for r in px])
    iv = np.array([int(r["interval_id"]) for r in px])
    st = {}
    for r in csv.DictReader(open(f"{s}/settlement_value.csv")):
        st.setdefault(r["product_id"], float(r["settlement_price"]))
    return X, iv, np.array([st[k] for k in IDS])


def run(X, iv, settle, k=0.5, hedge=True, flip_cost=True, closing_rows=None):
    T = len(X)
    G = (X[:, :NB] @ F["W"].T + F["c"]) - X
    last_iv = iv.max()
    closing = iv >= last_iv if closing_rows is None else np.arange(T) >= T - closing_rows
    sgn = np.zeros(N); pos = np.zeros(N); cash = 0.0; fees = 0.0; trades = 0
    Wf = F["W"][NB:]                                           # (formula, base) loadings
    for t in range(T):
        g = G[t, NB:] / SD[NB:]
        up, dn = g > k, g < -k
        sgn_f = sgn[NB:]
        sgn_f[up] = 1.0; sgn_f[dn] = -1.0
        sgn[NB:] = sgn_f
        lim = LIM_E if closing[t] else LIM_I
        tgt = np.zeros(N)
        tgt[NB:] = sgn[NB:] * lim[NB:]
        if hedge:
            tgt[:NB] = np.clip(-(tgt[NB:] @ Wf), -lim[:NB], lim[:NB])
        d = np.round(tgt - pos)
        if np.any(d):
            cash -= float(d @ X[t]); f = float(np.abs(d) @ FEE); fees += f; cash -= f; trades += int(np.count_nonzero(d))
            pos += d
    return cash + float(pos @ settle), fees, trades


def official_books():
    agg = collections.defaultdict(float); n = 0
    for f in sorted(glob.glob(str(D / "session_*" / "trades.csv"))):
        s = os.path.dirname(f)
        if not os.path.exists(f"{s}/settlement_value.csv"):
            continue
        st = {}
        for r in csv.DictReader(open(f"{s}/settlement_value.csv")):
            st.setdefault(r["product_id"], float(r["settlement_price"]))
        n += 1
        for t in csv.DictReader(open(f)):
            if t["counterparty"] == "exchange":
                sg = 1 if t["side"] == "BUY" else -1
                agg[t["team"]] += sg * float(t["quantity"]) * (st[t["product_id"]] - float(t["price"])) - float(t["fee"])
    return {t: v / max(1, n) for t, v in agg.items()}, n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=float, nargs="*", default=[0.0, 0.25, 0.5, 0.75, 1.0, 1.5])
    ap.add_argument("--sessions", type=int, default=0)
    a = ap.parse_args()
    ss = sessions()[: a.sessions or None]
    data = [load(s) for s in ss]
    print(f"{len(ss)} official R4 sessions with prices + settlement")
    for hedge in (True, False):
        for k in a.k:
            r = np.array([run(X, iv, st, k, hedge) for X, iv, st in data])
            print(f"  hedge={hedge!s:<5} k={k:<4}  book after fees {r[:, 0].mean():>9,.0f} (sd {r[:, 0].std():>7,.0f})  fees {r[:, 1].mean():>7,.0f}  trades {r[:, 2].mean():>6,.0f}")
    ob, n = official_books()
    top = sorted(ob.items(), key=lambda kv: -kv[1])[:6]
    print(f"official exchange book after fees ({n} sessions with trades): " + ", ".join(f"{t} {v:,.0f}" for t, v in top) +
          f"; 3089 {ob.get('3089', 0):,.0f}")


if __name__ == "__main__":
    main()
