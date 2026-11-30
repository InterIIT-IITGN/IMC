"""(R9 copy of round8/analysis/live/bt_decomp.py: customer types and the markout horizon read from each session's
truth.json, so it works for any round; "mH" = markout over the customers' horizon.)

The live-session decomposition (extract.py) applied to our real-time backtester sessions, so a candidate's profile can be
set beside the live leaders' (customer edge / alpha by customer type, exchange economics by time after the open).

    python round8/analysis/live/bt_decomp.py round8/results/bt_e12 [--bots harsh_v1,raj_v3] [--max 30]

Settlement prices from results.json, impact cap range and half-life sigma from truth.json (the session's hidden settings).
"""
import argparse
import glob
import json
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "round8", "analysis", "live"))
from extract import TBUCKETS, load_specs  # noqa: E402

SMART = {"EL5P", "WL2X", "HL4I"}
DUMB = {"FI8G", "MH8G", "WC5L"}
TB = ["0-0.1", "0.1-0.25", "0.25-0.5", "0.5-1", "1-2", "2-3.5", "3.5+"]


def one(d, specs, lks):
    truth = json.load(open(os.path.join(d, "truth.json")))
    roster = truth["hidden"]["ROSTER"]; H = int(truth["hidden"]["HORIZON_INTERVALS"])
    smart = {c for c, x in roster.items() if x > 0.53}; dumb = {c for c, x in roster.items() if x < 0.47}
    res = json.load(open(os.path.join(d, "results.json")))
    S = res["prices"]
    clo, chi = truth["hidden"]["IMPACT_CAP"]
    t = pd.read_csv(os.path.join(d, "trades.csv"), usecols=["trade_no", "time_utc", "interval_id", "price_version", "dealer_id",
                                                           "counterparty", "customer_id", "product_id", "side", "quantity",
                                                           "price", "fee", "reference_price"])
    t["ts"] = (pd.to_datetime(t.time_utc, format="ISO8601", utc=True) - pd.Timestamp(0, tz="UTC")) / pd.Timedelta(seconds=1)   # unit-safe (pandas 3 parses to ms)
    t["ts"] -= t.ts.min()
    t["sgn"] = np.where(t.side == "BUY", 1.0, -1.0)
    t["ex"] = t.counterparty == "exchange"
    t = t.sort_values(["product_id", "ts", "price_version"]).reset_index(drop=True)
    xb = np.zeros(len(t))
    for p, idx in t.groupby("product_id").indices.items():
        k = specs[p]["liquidity"]
        lam = math.log(2) / specs[p]["impact_half_life"]
        cap = chi * (clo / chi) ** ((math.log(k) - lks.min()) / (lks.max() - lks.min()))
        X, tp = 0.0, 0.0
        ts = t.ts.to_numpy()[idx]; a = (t.sgn * t.quantity).to_numpy()[idx] / k; ex = t.ex.to_numpy()[idx]
        out = np.empty(len(idx))
        for j in range(len(idx)):
            if ts[j] > tp:
                X *= math.exp(-lam * (ts[j] - tp)); tp = ts[j]
            X = max(-cap, min(cap, X))
            out[j] = X
            if ex[j]:
                X += a[j]
        xb[idx] = out
    t["Fh"] = t.reference_price * np.exp(-xb)
    Sv = t.product_id.map(S).to_numpy()
    q = t.quantity.to_numpy(); sg = t.sgn.to_numpy()
    t["slip"] = sg * q * (t.reference_price - t.price)
    t["prem"] = sg * q * (t.Fh - t.reference_price)
    t["alpha"] = sg * q * (Sv - t.Fh)
    t["notional"] = q * t.price
    # fair at the close of interval i: last estimated fair of any exchange trade on the product in interval i
    fc = t[t.ex].groupby(["product_id", "interval_id"]).Fh.last().unstack("interval_id")
    fc = fc.reindex(columns=range(1, int(t.interval_id.max()) + 1)).ffill(axis=1)
    for h in (1, H):
        tgt = np.minimum(t.interval_id.to_numpy() + np.where(t.ex, h - 1, h), fc.shape[1])
        fut = fc.to_numpy()[fc.index.get_indexer(t.product_id), tgt - 1]
        t["m1" if h == 1 else "m6"] = np.where(np.isnan(fut), 0.0, sg * q * (fut - t.Fh))
    cu_t = t[~t.ex].groupby("interval_id").ts.min()
    opn = cu_t.shift(1).reindex(range(1, int(t.interval_id.max()) + 1)).interpolate(limit_direction="both").fillna(0.0)
    t["dt"] = t.ts - t.interval_id.map(opn)
    t["ctype"] = np.where(t.customer_id.isin(smart), "smart", np.where(t.customer_id.isin(dumb), "dumb", "normal"))
    t["tb"] = pd.cut(t.dt, TBUCKETS, labels=False, right=False)
    cu = t[~t.ex].groupby(["dealer_id", "ctype"])[["quantity", "notional", "slip", "prem", "alpha", "m1", "m6"]].sum()
    cu["n"] = t[~t.ex].groupby(["dealer_id", "ctype"]).size()
    ex = t[t.ex].groupby(["dealer_id", "tb"])[["quantity", "notional", "slip", "prem", "alpha", "fee", "m1", "m6"]].sum()
    return cu, ex


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--bots", default="")
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--round", default="r9")
    a = ap.parse_args()
    specs, _ = load_specs(a.round)
    lks = np.log([s["liquidity"] for s in specs.values()])
    dirs = sorted(d for d in glob.glob(os.path.join(a.out, "s*")) if os.path.exists(os.path.join(d, "results.json")))[:a.max]
    CU, EX = [], []
    for d in dirs:
        c, e = one(d, specs, lks)
        CU.append(c); EX.append(e)
        print("done", d, flush=True, file=sys.stderr)
    n = len(dirs)
    cu = sum(CU[1:], CU[0].copy()) if False else pd.concat(CU).groupby(level=[0, 1]).sum() / n
    ex = pd.concat(EX).groupby(level=[0, 1]).sum() / n
    bots = a.bots.split(",") if a.bots else sorted(set(cu.index.get_level_values(0)))
    print(f"# Backtest decomposition: {a.out} ({n} sessions; per session)\n")
    print("## Customers by type (edge = slip+prem vs fair, alpha = fill -> settlement, bps of notional)\n")
    print("| bot | type | fills | notional | edge bps | m1 bps | mH bps | alpha bps | net |\n|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for b in bots:
        for ty in ["smart", "normal", "dumb"]:
            if (b, ty) in cu.index:
                r = cu.loc[(b, ty)]
                print(f"| {b} | {ty} | {r.n:,.0f} | {r.notional / 1e6:.2f}M | {(r.slip + r.prem) / r.notional * 1e4:.2f} | "
                      f"{r.m1 / r.notional * 1e4:.2f} | {r.m6 / r.notional * 1e4:.2f} | {r.alpha / r.notional * 1e4:.2f} | {r.slip + r.prem + r.alpha:,.0f} |")
    print("\n## Exchange by seconds after the interval open (bps of notional; net = slip + prem + alpha - fee)\n")
    print("| bot | bucket | units | notional | slip | prem | m1 | alpha | net bps | net |\n|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for b in bots:
        if b not in ex.index.get_level_values(0):
            continue
        for tb, r in ex.loc[b].iterrows():
            net = r.slip + r.prem + r.alpha - r.fee
            print(f"| {b} | {TB[int(tb)]} | {r.quantity:,.0f} | {r.notional / 1e6:.1f}M | {r.slip / r.notional * 1e4:.2f} | "
                  f"{r.prem / r.notional * 1e4:.2f} | {r.m1 / r.notional * 1e4:.2f} | {r.alpha / r.notional * 1e4:.2f} | {net / r.notional * 1e4:.2f} | {net:,.0f} |")
        tot = ex.loc[b].sum()
        print(f"| {b} | all | {tot.quantity:,.0f} | {tot.notional / 1e6:.1f}M | {tot.slip / tot.notional * 1e4:.2f} | "
              f"{tot.prem / tot.notional * 1e4:.2f} | {tot.m1 / tot.notional * 1e4:.2f} | {tot.alpha / tot.notional * 1e4:.2f} | "
              f"{(tot.slip + tot.prem + tot.alpha - tot.fee) / tot.notional * 1e4:.2f} | {tot.slip + tot.prem + tot.alpha - tot.fee:,.0f} |")


if __name__ == "__main__":
    main()
