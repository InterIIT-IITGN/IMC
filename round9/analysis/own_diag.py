"""Where our own_body bots gain and lose in a real-time field, against the exact clean prices (the R8-live cuts, R9 data).

    python round9/analysis/own_diag.py round9/results/bt9_ob 12 own_base,ob_cheap,harsh_r9,ob_rank

Exchange fills: edge vs clean, impact on the screen in the fill's direction, time in the interval, add / cut, size,
net = edge + clean move to the end of the session - fee. Customer fills: edge, add / cut, customer class, size, net.
Diagnostic only; decisions come from paired real-time sessions.
"""
import glob
import os
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from round8.backtest.gen_session import TICKS, Fit  # noqa: E402
from batch_diag import clean_path  # noqa: E402

FIT = None
BOTS = []


def init(bots):
    global FIT, BOTS
    FIT = Fit("r9")
    BOTS = bots


def one(d):
    P, truth = clean_path(d, FIT, "r9")
    ro = truth["hidden"]["ROSTER"]
    LP = np.log(P)
    col = {p: i for i, p in enumerate(FIT.products)}
    t = pd.read_csv(os.path.join(d, "trades.csv"), usecols=["time_utc", "interval_id", "dealer_id", "counterparty", "customer_id",
                                                           "product_id", "side", "quantity", "price", "reference_price",
                                                           "position_after", "fee"])
    t["ts"] = (pd.to_datetime(t.time_utc, format="ISO8601", utc=True) - pd.Timestamp(0, tz="UTC")) / pd.Timedelta(seconds=1)
    t = t.sort_values("ts", kind="stable")
    ex = (t.counterparty == "exchange").to_numpy()
    t["dt"] = t.ts - t.interval_id.map(t[ex].groupby("interval_id").ts.min())
    jj = t.product_id.map(col).to_numpy()
    ref = np.log(t.reference_price.to_numpy())
    dtv = t.dt.to_numpy()
    k_ = t.interval_id.to_numpy()
    rows = np.zeros(len(t), dtype=int)
    e_idx = np.nonzero(ex)[0]
    for k, pos in pd.Series(np.arange(len(e_idx))).groupby(k_[e_idx]).indices.items():
        idx = e_idx[pos]
        first = idx[~pd.Series(jj[idx]).duplicated().to_numpy()]
        best = None
        for r0 in range(TICKS):
            for ph in (0.0, 0.25):
                rr = np.minimum(TICKS * (k - 1) + r0 + np.floor((dtv[first] + ph) / 0.5).astype(int), len(P) - 1)
                sc = np.median(np.abs(ref[first] - LP[rr, jj[first]]))
                if best is None or sc < best[0]:
                    best = (sc, r0, ph)
        _, r0, ph = best
        rows[idx] = np.minimum(TICKS * (k - 1) + r0 + np.floor((dtv[idx] + ph) / 0.5).astype(int), len(P) - 1)
    cu = ~ex
    rows[cu] = np.minimum(TICKS * k_[cu] - 1, len(P) - 1)            # customer fills: at the match, the interval's end
    t["row"] = rows
    t = t[t.dealer_id.isin(BOTS)].copy()
    j, r = t.product_id.map(col).to_numpy(), t.row.to_numpy()
    sg = np.where(t.side == "BUY", 1.0, -1.0)
    C = LP[r, j]
    t["nt"] = t.quantity * t.price
    t["edge"] = sg * (C - np.log(t.price.to_numpy())) * 1e4
    t["imp"] = sg * (np.log(t.reference_price.to_numpy()) - C) * 1e4
    t["m5"] = sg * (LP[np.minimum(r + 5 * TICKS, len(P) - 1), j] - C) * 1e4
    t["mS"] = sg * (LP[-1, j] - C) * 1e4
    t["feeb"] = t.fee.fillna(0.0) / t.nt * 1e4
    t["net"] = t.edge + t.mS - t.feeb
    pos0 = t.position_after - sg * t.quantity
    t["ac"] = np.where(pos0 * sg >= 0, "add", "cut")
    t["ex"] = (t.counterparty == "exchange").to_numpy()
    x = t.customer_id.map(ro).fillna(0.5)
    t["ct"] = np.where(x > 0.52, "smart", np.where(x < 0.48, "dumb", "norm"))
    for c in ("edge", "imp", "m5", "mS", "net"):
        t["w" + c] = t[c] * t.nt
    return t[["dealer_id", "ex", "dt", "quantity", "nt", "ac", "ct", "imp", "wedge", "wimp", "wm5", "wmS", "wnet"]]


def tab(x, key, n):
    g = x.groupby(["dealer_id", key], observed=True)
    s = g[["nt", "wedge", "wimp", "wm5", "wmS", "wnet"]].sum()
    o = pd.DataFrame({"fills": g.size() / n, "nt_M": s.nt / n / 1e6})
    for c in ("edge", "imp", "m5", "mS", "net"):
        o[c] = s["w" + c] / s.nt
    o["net5"] = (s.wedge + s.wm5) / s.nt - 2.0
    o["net_k"] = s.wnet / n / 1e7
    o["net5_k"] = o.net5 * s.nt / n / 1e7
    return o.round(1)


def main():
    out, n, bots = sys.argv[1], int(sys.argv[2]), sys.argv[3].split(",")
    dirs = sorted(d for d in glob.glob(f"{out}/s*") if os.path.exists(f"{d}/summary.json"))[:n]
    with Pool(min(8, len(dirs)), initializer=init, initargs=(bots,)) as p:
        T = pd.concat(p.map(one, dirs))
    n = len(dirs)
    pd.set_option("display.width", 250); pd.set_option("display.max_rows", 400)
    e, c = T[T.ex].copy(), T[~T.ex].copy()
    e["tb"] = pd.cut(e.dt, [-1, 0.25, 0.5, 1, 2, 3, 4.5, 99], labels=["<0.25", "<0.5", "<1", "<2", "<3", "<4.5", ">=4.5"])
    e["impb"] = pd.cut(e.imp, [-1e9, -30, -10, -3, 3, 10, 30, 1e9], labels=["<-30", "-30..-10", "-10..-3", "-3..3", "3..10", "10..30", ">30"])
    e["impf"] = pd.cut(e.imp, [-1e9, -60, -30, -15, 0, 15, 30, 45, 60, 90, 1e9])
    e["qb"] = pd.cut(e.quantity, [0, 1, 2, 4, 8, 1e9], labels=["1", "2", "3-4", "5-8", "9+"])
    c["nb"] = pd.cut(c.nt, [0, 400, 1600, 6000, 1e12], labels=["<400", "400-1.6k", "1.6k-6k", ">6k"])
    e["all"] = "all"; c["all"] = "all"
    print(f"# {out}: {n} sessions; bps of notional; net = edge + clean move to the session end - fee")
    for key in ("all", "tb", "impb", "impf", "ac", "qb"):
        print(f"\n## exchange by {key}\n", tab(e, key, n).to_string())
    for key in ("all", "nb", "ct", "ac"):
        print(f"\n## customers by {key}\n", tab(c, key, n).to_string())


if __name__ == "__main__":
    main()
