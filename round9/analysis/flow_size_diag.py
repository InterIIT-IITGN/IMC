"""Customer flow by order size in real-time backtester sessions (diagnostic only, not a ranking tool).

    python3 round9/analysis/flow_size_diag.py out/bt9_b [--bots raj_v3,raj_ob10] [--max 9]

Each session's RFQs (all of them, filled or not) are regenerated from its seed (round8/backtest/gen_session.generate, as in
batch_diag.py). RFQs are bucketed by notional (quantity x clean price at the interval open) into the R9 kit's quartiles:
<= 678 / <= 1,682 / <= 4,823 / larger (round9/analysis: the smallest 25 % hold 1.4 % of all customer notional).
Per bucket and session: RFQs, how many filled, who won them, and the winning edge in bps of the screen
(reference_price; + = the dealer sold above / bought below it), plus the cost of a fill in currency.
"""
import argparse
import glob
import json
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from round8.backtest.gen_session import TICKS, Fit, generate  # noqa: E402

CUTS = [0.0, 678.0, 1682.0, 4823.0, np.inf]
NAMES = ["Q1 <=678", "Q2 <=1682", "Q3 <=4823", "Q4 larger"]


def one(d, fit, rn):
    import importlib
    truth = json.load(open(os.path.join(d, "truth.json")))
    h = truth["hidden"]
    info = importlib.import_module(f"{rn}.{rn}_exchange").ROUND_INFO
    P, orders, start = generate(fit, truth["seed"], truth["intervals"], int(h["HORIZON_INTERVALS"]), h["ROSTER"],
                                info["MAX_RFQS_PER_INTERVAL"], info["SETTLE_DELAY_INTERVALS"])
    assert start == truth["history_start_row"], "regenerated path differs from the session's"
    r = pd.DataFrame(orders, columns=["interval_id", "order_id", "customer_id", "product_id", "side", "quantity"])
    col = {p: i for i, p in enumerate(fit.products)}
    r0 = TICKS * (r.interval_id.to_numpy() - 1)
    r["clean"] = P[r0, r.product_id.map(col).to_numpy()]
    r["notional"] = r.clean * r.quantity
    r["bucket"] = pd.cut(r.notional, CUTS, labels=False, right=True)
    t = pd.read_csv(os.path.join(d, "trades.csv"), usecols=["dealer_id", "counterparty", "order_id", "customer_side",
                                                            "quantity", "price", "reference_price"])
    t = t[t.counterparty != "exchange"]
    t = t.drop_duplicates("order_id")
    s = np.where(t.customer_side == "BUY", 1.0, -1.0)
    t = t.assign(edge=s * (t.price / t.reference_price - 1.0) * 1e4)
    m = r.merge(t[["order_id", "dealer_id", "edge", "price"]], on="order_id", how="left")
    m["cost"] = -m.edge / 1e4 * m.notional          # what the winner paid the customer vs the screen (+ = paid)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--bots", default="raj_v3")
    ap.add_argument("--round", default="r9")
    ap.add_argument("--max", type=int, default=9)
    a = ap.parse_args()
    fit = Fit(a.round)
    bots = a.bots.split(",")
    S = []
    for d in sorted(glob.glob(os.path.join(a.dir, "s*")))[:a.max]:
        if not os.path.exists(os.path.join(d, "trades.csv")):
            continue
        S.append(one(d, fit, a.round))
        print("done", d, flush=True)
    n = len(S)
    A = pd.concat(S, keys=range(n), names=["sess"]).reset_index(level=0)
    print(f"\n{n} sessions; RFQs / session {len(A) / n:.0f}; filled {A.dealer_id.notna().mean():.1%}\n")
    print("| bucket | RFQs / s | filled | winner edge p10 / p50 / p90 (bps) | " + " | ".join(f"{b} fills / s, p50 edge" for b in bots)
          + " | top winners (fills / s) |")
    print("|---|---:|---:|---|" + "---|" * len(bots) + "---|")
    for q in range(4):
        x = A[A.bucket == q]
        f = x[x.dealer_id.notna()]
        e = np.percentile(f.edge, [10, 50, 90]) if len(f) else [np.nan] * 3
        cells = []
        for b in bots:
            fb = f[f.dealer_id == b]
            cells.append(f"{len(fb) / n:.0f}, {fb.edge.median():.0f}" if len(fb) else "0")
        top = f.dealer_id.value_counts().head(4)
        tops = ", ".join(f"{k} {v / n:.0f}" for k, v in top.items())
        print(f"| {NAMES[q]} | {len(x) / n:.0f} | {len(f) / max(len(x), 1):.0%} | {e[0]:.0f} / {e[1]:.0f} / {e[2]:.0f} | "
              + " | ".join(cells) + f" | {tops} |")
    print("\nCost of beating the field: per bucket, the winning edge's quantiles in CURRENCY per order (+ = the winner paid)\n")
    print("| bucket | median notional | cost p50 | cost p90 | cost to beat p90 winner by 5 bps |")
    print("|---|---:|---:|---:|---:|")
    for q in range(4):
        f = A[(A.bucket == q) & A.dealer_id.notna()]
        print(f"| {NAMES[q]} | {A[A.bucket == q].notional.median():.0f} | {f.cost.median():.2f} | {f.cost.quantile(0.9):.2f} | "
              f"{((-f.edge.quantile(0.1) + 5) / 1e4 * f.notional).median():.2f} |")
    # orders a bot could add: unfilled small RFQs (nobody quoted inside the customer's limit) and RFQs won by others
    print("\nPer bucket and session: RFQs nobody filled / filled by others than the listed bots\n")
    for q in range(4):
        x = A[A.bucket == q]
        print(f"{NAMES[q]}: unfilled {x.dealer_id.isna().sum() / n:.0f}, others {(x.dealer_id.notna() & ~x.dealer_id.isin(bots)).sum() / n:.0f}")


if __name__ == "__main__":
    main()
