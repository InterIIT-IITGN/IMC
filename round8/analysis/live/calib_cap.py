"""Estimate the live (hidden) impact cap per product from the organisers' session logs.

    python round8/analysis/live/calib_cap.py --round r7 --src /live/r7/unzipped/sessions --sessions 1,2

The engine (rfq/models.py add_impact, rfq/engine.py walk_the_book): an exchange order of n lots on a product with outstanding
log impact X0 (clipped to +-cap) fills lot i at U e^(X0 +- i/k) up to the cap and at U e^(+-cap) beyond it; the raw total is
scaled back onto the cap before each new trade. For every candidate cap we rebuild X0 before each trade (one exponential with
the product's mean half-life) and predict the fill price; the cap that predicts the fills best wins. The kit interpolates caps
on log k between a hidden (low, high) range (kit/round_kit.py caps_for), so we also fit that range.
"""
import argparse
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from extract import Src, load_specs  # noqa: E402

CAPS = [0.0015, 0.002, 0.003, 0.004, 0.005, 0.006, 0.008, 0.010, 0.012, 0.015, 0.02, 0.03, 0.05, 1.0]


def avg_fill(x0, cap, s, n, k):
    """walk_the_book average fill relative to U (unimpacted)."""
    within = max(0, min(n, math.floor((cap - s * x0) * k + 1e-9)))
    tot = 0.0
    if within:
        # sum_{i=1..w} e^(x0 + s i/k) = e^x0 * e^(s/k) (e^(s w/k) - 1)/(e^(s/k) - 1)
        r = math.exp(s / k)
        tot = math.exp(x0) * r * (r ** within - 1) / (r - 1)
    if n > within:
        tot += (n - within) * math.exp(s * cap)
    return tot / n


def run_product(ts, sg, q, ref, price, k, hl, cap):
    lam = math.log(2) / hl
    X = 0.0
    tp = 0.0
    err = 0.0
    for j in range(len(ts)):
        if ts[j] > tp:
            X *= math.exp(-lam * (ts[j] - tp))
            tp = ts[j]
        if abs(X) > cap:
            X = math.copysign(cap, X)
        s = sg[j]
        n = int(round(q[j]))
        U = ref[j] / math.exp(X)
        pred = U * avg_fill(X, cap, s, n, k)
        err += abs(pred / price[j] - 1.0)
        X += s * n / k
    return err / max(1, len(ts)) * 1e4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", default="r7")
    ap.add_argument("--src", required=True)
    ap.add_argument("--sessions", default="1")
    ap.add_argument("--out", default="round8/analysis/live/summary_r7/impact_caps.csv")
    a = ap.parse_args()
    specs, _ = load_specs(a.round)
    src = Src(a.src)
    rows = []
    for sess in [int(x) for x in a.sessions.split(",")]:
        t = pd.read_csv(src.open(sess, "trades.csv"), usecols=["time_utc", "counterparty", "product_id", "side",
                                                               "quantity", "price", "reference_price", "price_version"])
        t = t[t.counterparty == "exchange"]
        t["ts"] = pd.to_datetime(t.time_utc, format="ISO8601").astype("int64") / 1e9
        t["ts"] -= t.ts.min()
        t = t.sort_values(["product_id", "ts", "price_version"])
        for p, g in t.groupby("product_id"):
            k = specs[p]["liquidity"]
            hl = specs[p]["impact_half_life"]
            args = (g.ts.tolist(), np.where(g.side == "BUY", 1, -1).tolist(), g.quantity.tolist(),
                    g.reference_price.tolist(), g.price.tolist(), k, hl)
            errs = [run_product(*args, cap) for cap in CAPS]
            rows.append(dict(session=sess, product=p, k=k, hl=hl, n=len(g), best=CAPS[int(np.argmin(errs))],
                             **{f"e{c}": e for c, e in zip(CAPS, errs)}))
        print("session", sess, "done", flush=True)
    df = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    df.to_csv(a.out, index=False)
    ecols = [f"e{c}" for c in CAPS]
    print("mean error (bps of price) by cap:", df[ecols].mean().round(3).to_dict())
    df["lk"] = np.log(df.k)
    df["q"] = pd.qcut(df.lk, 6, labels=False)
    print(df.groupby("q").agg(k=("k", "median"), best_med=("best", "median"), n=("n", "median")))
    # range fit: cap(k) = high*(low/high)**((log k - lo)/(hi - lo)) over the kit's own products
    logs = np.log([s["liquidity"] for s in specs.values()])
    lo, hi = logs.min(), logs.max()
    best = None
    for low in [0.001, 0.0015, 0.002, 0.003, 0.004, 0.005, 0.006]:
        for high in [0.003, 0.004, 0.005, 0.006, 0.008, 0.010, 0.012, 0.015, 0.02, 0.03]:
            if high < low:
                continue
            cap = high * (low / high) ** ((df.lk - lo) / (hi - lo))
            # interpolate each product's error curve at its cap (log-cap linear interpolation)
            lc = np.log(CAPS)
            e = [np.interp(np.log(c), lc, row) for c, row in zip(cap, df[ecols].to_numpy())]
            m = float(np.mean(e))
            if best is None or m < best[0]:
                best = (m, low, high)
    print("best (low, high) range:", best)


if __name__ == "__main__":
    main()
