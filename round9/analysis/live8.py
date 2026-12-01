"""Who earned what in live R8 (organisers' sessions.zip): exchange by second of the interval, customers by order size.

    python round9/analysis/live8.py DIR 1 60        # DIR holds sessions__session_<x>__{trades,settlement_value}.csv

Fair at each fill = screen without the outstanding impact, rebuilt from every team's exchange fills (kit half-lives, cap
[0.002, 0.010], as round8/analysis/live/extract.py). PnL of a fill = slip + prem + alpha - fee: slip = price vs screen,
prem = impact paid (-) or faded (+), alpha = fair -> settlement. One session in memory at a time. Read-only diagnostic.
"""
import gc
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from r8.r8_exchange import PRODUCT_SPECS as SP  # noqa: E402

TB = [-9, 0.1, 0.25, 0.5, 1, 2, 3, 9]
NB = [0, 200, 400, 800, 1600, 4000, 10000, 1e12]
SMART = {"EL5P", "WL2X", "HL4I"}
DUMB = {"FI8G", "MH8G", "WC5L"}
V = ["nt", "slip", "prem", "alpha", "fee", "m2", "m12"]


def load(d, s):
    cols = ["team", "time_utc", "interval_id", "counterparty", "customer_id", "product_id", "side", "quantity", "price", "fee",
            "reference_price", "position_after"]
    cat = {c: "category" for c in ("team", "counterparty", "customer_id", "product_id", "side")}
    t = pd.read_csv(f"{d}/sessions__session_{s}__trades.csv", usecols=cols, dtype={**cat, "team": str, "quantity": "float32"})
    ts = pd.to_datetime(t.pop("time_utc"), format="ISO8601", utc=True)
    t["ts"] = (ts - ts.min()) / pd.Timedelta(seconds=1)
    del ts
    t["team"] = t.team.astype("category")
    t["sg"] = np.where(t.side == "BUY", 1.0, -1.0)
    t["ex"] = (t.counterparty == "exchange").to_numpy()
    sv = pd.read_csv(f"{d}/sessions__session_{s}__settlement_value.csv").drop_duplicates("product_id")
    sv = sv.set_index("product_id").settlement_price
    lk = np.log([x["liquidity"] for x in SP.values()])
    ts, a, ex = t.ts.to_numpy(), (t.sg * t.quantity).to_numpy(), t.ex.to_numpy()
    X = np.zeros(len(t))
    XP = np.zeros(len(t))
    for p, ix in t.groupby("product_id", observed=True).indices.items():
        k = float(SP[p]["liquidity"])
        lam = math.log(2) / SP[p]["impact_half_life"]
        cap = 0.010 * (0.002 / 0.010) ** ((math.log(k) - lk.min()) / (lk.max() - lk.min()))
        x = tp = 0.0
        out, post = [], []
        for tt, aj, e in zip(ts[ix].tolist(), a[ix].tolist(), ex[ix].tolist()):
            if tt > tp:
                x *= math.exp(-lam * (tt - tp))
                tp = tt
            out.append(x)
            if e:
                x = min(cap, max(-cap, x + aj / k))
            post.append(x)
        X[ix] = out
        XP[ix] = post
    t["X"] = X
    t["XP"] = XP
    t["F"] = t.reference_price * np.exp(-X)
    S = t.product_id.astype(str).map(sv).to_numpy()
    q = t.sg * t.quantity
    t["nt"] = t.quantity * t.price
    t["slip"] = q * (t.reference_price - t.price)
    t["prem"] = q * (t.F - t.reference_price)
    t["alpha"] = q * (S - t.F)
    opn = t[t.ex].groupby("interval_id").ts.min()
    t["dt"] = t.ts - t.interval_id.map(opn)
    # fair move to the end of this interval + 2 / + 12 intervals later (less noisy than settlement)
    fc = t[t.ex].groupby(["product_id", "interval_id"], observed=True).F.last().unstack()
    fc = fc.reindex(columns=range(1, int(t.interval_id.max()) + 1)).ffill(axis=1).bfill(axis=1)
    M, r = fc.to_numpy(), fc.index.get_indexer(t.product_id)
    for h in (2, 12):
        c = np.minimum(t.interval_id.to_numpy() - 1 + h, M.shape[1] - 1)
        t[f"m{h}"] = q * (M[r, c] - t.F)
        t[f"r{h}"] = np.log(M[r, c] / t.F)
    c = t.customer_id.astype(str)
    t["ct"] = np.where(c.isin(SMART), "smart", np.where(c.isin(DUMB), "dumb", "norm"))
    return t


def main():
    d, sess = sys.argv[1], sys.argv[2:]
    n = len(sess)
    A = {k: [] for k in ("ex", "tb", "qb", "add", "cu", "nb", "cb", "med", "fade", "who")}
    for s in sess:
        t = load(d, s)
        print("loaded", s, len(t), flush=True, file=sys.stderr)
        agg = lambda x, k: x.groupby(k, observed=True)[V].sum().assign(n=x.groupby(k, observed=True).size(),
                                                                   q=x.groupby(k, observed=True).quantity.sum())
        e = t[t.ex].copy()
        e["tb"] = pd.cut(e.dt, TB, labels=[f"<{x:g}" for x in TB[1:]])
        e["qb"] = pd.cut(e.quantity, [0, 1, 2, 4, 8, 16, 1e9], labels=["1", "2", "3-4", "5-8", "9-16", "17+"])
        before = e.position_after - e.sg * e.quantity
        e["add"] = np.where(before * e.sg >= 0, "add", "cut")
        # the screen right after the last trade of each (product, interval, time bucket): does fading the push pay?
        last = e.groupby(["product_id", "interval_id", "tb"], observed=True).tail(1)
        # screens: LS[p, k] = after the last trade of interval k, BO[p, k] = before the first trade of interval k
        rng = range(1, int(e.interval_id.max()) + 1)
        ls = last.assign(v=np.log(last.F) + last.XP).groupby(["product_id", "interval_id"], observed=True).v.last().unstack()
        ls = ls.reindex(columns=rng).ffill(axis=1).bfill(axis=1)
        bo = e.groupby(["product_id", "interval_id"], observed=True).reference_price.first().unstack().reindex(columns=rng)
        bo = np.log(bo).bfill(axis=1).ffill(axis=1)
        last = last[last.interval_id <= 385]
        scr = np.log(last.F) + last.XP; g0 = np.sign(last.XP); ii = ls.index.get_indexer(last.product_id); kk = last.interval_id.to_numpy() - 1
        last = last.assign(e0=-g0 * (ls.to_numpy()[ii, kk] - scr) * 1e4, b1=-g0 * (bo.to_numpy()[ii, kk + 1] - scr) * 1e4,
                           e1=-g0 * (ls.to_numpy()[ii, kk + 1] - scr) * 1e4, b2=-g0 * (bo.to_numpy()[ii, kk + 2] - scr) * 1e4,
                           b3=-g0 * (bo.to_numpy()[ii, kk + 3] - scr) * 1e4)
        g = np.sign(last.XP)
        last = last.assign(ax=last.XP.abs() * 1e4, f2=(last.XP.abs() - g * last.r2) * 1e4, f12=(last.XP.abs() - g * last.r12) * 1e4,
                           xb=pd.cut(last.XP.abs() * 1e4, [0, 5, 10, 20, 30, 45, 60, 101]))
        A["fade"].append(last.groupby(["tb", "xb"], observed=True)[["ax", "f2", "f12", "e0", "b1", "e1", "b2", "b3"]].sum()
                         .assign(n=last.groupby(["tb", "xb"], observed=True).size()))
        ee = e[e.interval_id <= 385]
        ee = ee.assign(fx=pd.cut(ee.sg * ee.X * 1e4, [-101, -30, -15, -5, 5, 15, 30, 45, 101]), late=np.where(ee.dt > 1, ">1s", "<1s"))
        A["who"].append(agg(ee, ["late", "fx"]))
        c = t[~t.ex].copy()
        c["nb"] = pd.cut(c.nt, NB, labels=[f"{int(x)}+" for x in NB[:-1]])
        c["eb"] = (c.slip + c.prem) / c.nt * 1e4
        A["ex"].append(agg(e, "team")); A["tb"].append(agg(e, ["team", "tb"])); A["qb"].append(agg(e, ["team", "qb"]))
        A["add"].append(agg(e, ["team", "add"])); A["cu"].append(agg(c, ["team", "ct"])); A["nb"].append(agg(c, ["team", "nb"]))
        A["cb"].append(agg(c, "team")); A["med"].append(c.groupby(["team", "nb"], observed=True).eb.median())
        del t, e, c
        gc.collect()
    R = {k: pd.concat(v).groupby(level=list(range(v[0].index.nlevels)), observed=True).sum() / n for k, v in A.items() if k != "med"}
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 500)

    def bps(x, fee=True):
        net = x.slip + x.prem + x.alpha - (x.fee if fee else 0)
        return pd.DataFrame({"n": x.n, "q": x.q / x.n, "nt_M": x.nt / 1e6, "slip": x.slip / x.nt * 1e4, "prem": x.prem / x.nt * 1e4,
                             "m2": x.m2 / x.nt * 1e4, "m12": x.m12 / x.nt * 1e4, "alpha": x.alpha / x.nt * 1e4,
                             "net_bps": net / x.nt * 1e4, "net": net})
    T = bps(R["ex"]).join(bps(R["cb"], False)[["n", "nt_M", "slip", "prem", "m12", "alpha", "net"]], rsuffix="_cu")
    T["pnl"] = T.net + T.net_cu
    print(f"# {n} session(s), per session. Exchange | customers (bps of notional)\n", T.sort_values("pnl", ascending=False).round(1).to_string())
    for f in ["7882", "5709", "4389", "5624", "2152", "8511", "7669", "3089"]:
        print(f"\n## {f} exchange by seconds after the first trade of the interval")
        print(bps(R["tb"].loc[f]).round(1).to_string())
        print(f"-- {f} by trade size"); print(bps(R["qb"].loc[f]).round(1).to_string())
        print(f"-- {f} adding to / cutting a position"); print(bps(R["add"].loc[f]).round(1).to_string())
        print(f"-- {f} customers by type"); print(bps(R["cu"].loc[f], False).round(1).to_string())
    f = R["fade"]
    print("## Screen after the last trade in the bucket: gain (bps, before fee and walk) of trading AGAINST the push")
    print(pd.DataFrame({"n": f.n, "push": f.ax / f.n, "fade2": f.f2 / f.n, "fade12": f.f12 / f.n, **{"scr_" + c: f[c] / f.n for c in ("e0", "b1", "e1", "b2", "b3")}}).round(1).to_string())
    print("## All teams: exchange trades by the impact already in the trade's direction (- = fading)")
    print(bps(R["who"]).round(1).to_string())
    print("\n## customer fills per session by notional"); print(R["nb"].n.unstack().round(0).to_string())
    print("\n## net per fill (currency) by notional")
    v = R["nb"]; print(((v.slip + v.prem + v.alpha) / v.n).unstack().round(1).to_string())
    print("\n## median edge vs fair (bps) by notional"); print(pd.concat(A["med"], axis=1).mean(axis=1).unstack().round(0).to_string())


if __name__ == "__main__":
    main()
