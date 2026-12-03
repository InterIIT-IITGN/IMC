"""Customer fills by order size and by 100-interval block, per dealer (diagnostic only, not a ranking tool).

    python3 round9/analysis/fills_by_quarter.py out/bt9_ic --bots c4s_sa,fade

Reads each completed session's trades.csv (customer trades only). Size buckets use the trade's notional with the R9 kit's
quartile cuts (<= 678 / <= 1,682 / <= 4,823 / larger), as in flow_size_diag.py (which uses the clean price at the interval
open; the two agree to within a few fills). Prints fills a session per bucket, and the mid + large (Q3 + Q4) fills a
session in each block of 100 intervals: a budget squeeze shows as fills falling off later in the session.
"""
import argparse
import glob
import json
import os

import numpy as np
import pandas as pd

CUTS = [0.0, 678.0, 1682.0, 4823.0, np.inf]
NAMES = ["Q1 <=678", "Q2 <=1682", "Q3 <=4823", "Q4 larger"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--bots", required=True)
    a = ap.parse_args()
    bots = a.bots.split(",")
    frames = []
    for d in sorted(glob.glob(os.path.join(a.dir, "s*"))):
        s = os.path.join(d, "summary.json")
        if not os.path.exists(s) or json.load(open(s)).get("status") != "completed":
            continue
        t = pd.read_csv(os.path.join(d, "trades.csv"), usecols=["interval_id", "dealer_id", "counterparty", "notional"])
        t = t[(t.counterparty != "exchange") & t.dealer_id.isin(bots)].copy()
        t["seed"] = os.path.basename(d)
        frames.append(t)
    t = pd.concat(frames)
    n = t.seed.nunique()
    t["bucket"] = pd.cut(t.notional, CUTS, labels=NAMES)
    t["block"] = (t.interval_id - 1) // 100
    print(f"# {a.dir}: {n} sessions, customer fills a session\n")
    print("| dealer | " + " | ".join(NAMES) + " | Q3 + Q4, int 1-100 | 101-200 | 201-300 | 301-400 |")
    print("|---" * 9 + "|")
    for b in bots:
        x = t[t.dealer_id == b]
        sz = [len(x[x.bucket == q]) / n for q in NAMES]
        big = x[x.bucket.isin(NAMES[2:])]
        blk = [len(big[big.block == k]) / n for k in range(4)]
        print(f"| {b} | " + " | ".join(f"{v:,.0f}" for v in sz + blk) + " |")


if __name__ == "__main__":
    main()
