"""Calibrate the rival field from the organisers' R4 live-session logs -> round5/sim/field_r4.json.

    python round5/sim/calibrate_field.py --r4 PATH/TO/IMC/r4      (the unzipped organisers' download; 1.9 GB, not in git)

What it stores (the simulator needs only the json, not the zip):
  * winning subsidy per unit vs the exchange price at the match, in bps, as 41 quantiles per cell
    (product price bin x size x interval phase), from every R4 customer fill (all R4 RFQs were filled and every winner priced through the exchange price)
  * who wins each price bin (share of fills per team), 3089 excluded (that is us)
  * each rival's exchange-trading PnL per session (gap arb, net of fees) relative to the best team, and its total PnL sd
"""
import argparse
import glob
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PHASES = [0, 10, 25, 50, 75, 1000]     # interval phase edges (R4 sessions had 100 intervals)
SIZES = [2.0, 4.0, 10.0]
Q = np.linspace(0, 1, 41)
US = 3089


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--r4", required=True)
    ap.add_argument("--out", default=str(HERE / "field_r4.json"))
    a = ap.parse_args()
    fills, ex = [], []
    for f in sorted(glob.glob(os.path.join(a.r4, "sessions", "*", "trades.csv"))):
        d = os.path.dirname(f)
        t = pd.read_csv(f, usecols=["session", "team", "interval_id", "counterparty", "product_id", "side", "quantity",
                                    "price", "fee", "reference_price"])
        c = t[t.counterparty != "exchange"].copy()
        c["sub"] = np.where(c.side == "BUY", 1, -1) * (c.price - c.reference_price)   # >0: price given away
        fills.append(c)
        if os.path.exists(os.path.join(d, "settlement_value.csv")):
            lp = pd.read_csv(os.path.join(d, "settlement_value.csv")).groupby("product_id").last_exchange_price.first()
            e = t[t.counterparty == "exchange"]
            g = (np.where(e.side == "BUY", 1, -1) * e.quantity * (e.product_id.map(lp) - e.price) - e.fee)
            ex.append(g.groupby(e.team).sum().rename(d))
        print(d, flush=True)
    C = pd.concat(fills)
    C["bps"] = C["sub"] / C.reference_price * 1e4
    C["lp"] = np.log(C.reference_price)
    edges = np.quantile(C.lp, np.linspace(0, 1, 11)); edges[0], edges[-1] = -np.inf, np.inf
    C["bin"] = np.digitize(C.lp, edges[1:-1])
    C["ph"] = np.digitize(C.interval_id, PHASES[1:-1])
    cells = {}
    for (b, s, p), g in C.groupby(["bin", "quantity", "ph"]):
        cells[f"{b}|{int(s)}|{p}"] = np.quantile(g.bps, Q).tolist()
    share = {}
    for b, g in C[C.team != US].groupby("bin"):
        v = g.team.value_counts(normalize=True)
        share[str(b)] = {str(k): float(x) for k, x in v.items()}
    E = pd.concat(ex, axis=1).mean(1)
    fp = pd.concat([pd.read_csv(f) for f in glob.glob(os.path.join(a.r4, "sessions", "*", "final_pnl.csv"))])
    sd = fp.groupby("team").pnl.std()
    mean = fp.groupby("team").pnl.mean()
    teams = sorted(int(t) for t in mean.index if int(t) != US)
    out = {"source": "R4 live logs, %d sessions with trades, %d with settlement" % (len(fills), len(ex)),
           "price_edges": edges[1:-1].tolist(), "phases": PHASES, "sizes": SIZES, "quantiles": Q.tolist(),
           "cells": cells, "share": share, "teams": teams,
           "arb": {str(t): float(E.get(t, 0.0)) for t in teams}, "arb_best": float(E.max()),
           "arb_ratio": {str(t): float(E.get(t, 0.0) / E.max()) for t in teams},
           "pnl_mean_r4": {str(t): float(mean[t]) for t in teams}, "pnl_sd_r4": {str(t): float(sd[t]) for t in teams},
           "fills_per_session": {str(k): float(v) for k, v in (C.groupby("team").size() / C.session.nunique()).items()}}
    Path(a.out).write_text(json.dumps(out))
    print("wrote", a.out, "cells", len(cells), "best arb %.0f" % E.max())


if __name__ == "__main__":
    main()
