"""How the exchange book behaves in real-time backtester sessions (diagnostic, not a ranking tool).

    python3 round9/analysis/book_diag.py out/bt9_b --bots raj_v3,harsh_v2 [--max 9]

Per bot, per session (then averaged):
- limit use: share of (product, interval close) where |position| >= 90 % / 99 % of the interval limit, and of the session
  limit; how much of the book's room is taken.
- arrival at the open: rank of the bot's first exchange trade among dealers in each interval, delay after the interval's
  first exchange trade, and how many other dealers had already traded the same product in the same direction.
- turnover: exchange units per interval vs mean |position|.
"""
import argparse
import ast
import glob
import json
import os
import re
from collections import defaultdict

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def specs(rn):
    src = open(os.path.join(ROOT, rn, f"{rn}_exchange.py")).read()
    i = src.index("PRODUCT_SPECS = ") + len("PRODUCT_SPECS = ")
    depth = 0
    for j in range(i, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                return ast.literal_eval(src[i:j + 1])


def one(d, bots, sp):
    t = pd.read_csv(os.path.join(d, "trades.csv"), usecols=["time_utc", "interval_id", "dealer_id", "counterparty",
                                                           "product_id", "side", "quantity", "position_after"])
    t["ts"] = (pd.to_datetime(t.time_utc, format="ISO8601", utc=True) - pd.Timestamp(0, tz="UTC")) / pd.Timedelta(seconds=1)   # unit-safe (pandas 3 parses to ms)
    ex = t[t.counterparty == "exchange"]
    first_iv = ex.groupby("interval_id").ts.min()
    out = {}
    for b in bots:
        tb = t[t.dealer_id == b]
        if tb.empty:
            continue
        # positions at each interval close (last position_after per product up to that interval)
        last = tb.groupby(["interval_id", "product_id"]).position_after.last().unstack().sort_index()
        last = last.reindex(range(1, int(t.interval_id.max()) + 1)).ffill().fillna(0.0)
        ilim = np.array([sp[p]["interval_max_long"] for p in last.columns], float)
        slim = np.array([sp[p]["max_long"] for p in last.columns], float)
        P = last.to_numpy()
        u = np.abs(P) / ilim
        r = {"use_i90": float((u >= 0.9).mean()), "use_i99": float((u >= 0.99).mean()),
             "use_s100": float((np.abs(P) >= slim).mean()), "mean_use": float(u.mean()),
             "n_products": len(last.columns)}
        eb = ex[ex.dealer_id == b]
        r["ex_units_per_iv"] = float(eb.quantity.sum() / t.interval_id.max())
        r["mean_abs_pos_units"] = float(np.abs(P).sum(axis=1).mean())
        # arrival: first trade of each dealer in each interval
        fd = ex.groupby(["interval_id", "dealer_id"]).ts.min().reset_index()
        fd["rank"] = fd.groupby("interval_id").ts.rank(method="first")
        fd["n"] = fd.groupby("interval_id").ts.transform("size")
        mine = fd[fd.dealer_id == b]
        r["rank_mean"] = float(mine["rank"].mean()); r["n_dealers_mean"] = float(mine.n.mean())
        r["first_share"] = float((mine["rank"] == 1).mean())
        r["delay_ms_med"] = float(np.median((mine.ts.to_numpy() - first_iv.loc[mine.interval_id].to_numpy()) * 1e3))
        # how many other dealers traded the same product / side earlier in the same interval, per unit we trade
        ex2 = ex.sort_values("ts")
        key = ex2.interval_id.astype(str) + "|" + ex2.product_id + "|" + ex2.side
        ex2 = ex2.assign(key=key)
        ex2["prior_units"] = ex2.groupby("key").quantity.cumsum() - ex2.quantity
        own_prior = ex2[ex2.dealer_id == b].groupby("key").quantity.cumsum() - ex2[ex2.dealer_id == b].quantity
        mb = ex2[ex2.dealer_id == b]
        r["units_before_us_same_dir"] = float(np.average(mb.prior_units - own_prior, weights=mb.quantity))
        out[b] = r
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--bots", default="raj_v3")
    ap.add_argument("--round", default="r9")
    ap.add_argument("--max", type=int, default=9)
    a = ap.parse_args()
    sp = specs(a.round)
    bots = a.bots.split(",")
    acc = defaultdict(list)
    for d in sorted(glob.glob(os.path.join(a.dir, "s*")))[:a.max]:
        if not os.path.exists(os.path.join(d, "trades.csv")):
            continue
        for b, r in one(d, bots, sp).items():
            acc[b].append(r)
        print("done", d, flush=True)
    keys = list(next(iter(acc.values()))[0])
    print("| bot | " + " | ".join(keys) + " |")
    print("|---|" + "---:|" * len(keys))
    for b, rs in acc.items():
        print(f"| {b} | " + " | ".join(f"{np.mean([r[k] for r in rs]):.3g}" for k in keys) + " |")


if __name__ == "__main__":
    main()
