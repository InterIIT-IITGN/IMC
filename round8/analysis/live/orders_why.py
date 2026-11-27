"""Why does one bot win more customer orders than another? Customer fills in a real-time backtest folder, per bot:
fills that ADD to |position| vs fills that REDUCE it (relief), how full the product was (|position| / interval limit)
just before the fill, the customer type, RFQ size and the product's formula depth.

    python round8/analysis/live/orders_why.py round8/results/bt_e14 [--bots raj_v3,best_r8,harsh_v1] [--max 30]
"""
import argparse
import csv
import importlib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
SMART = {"EL5P", "WL2X", "HL4I"}
DUMB = {"FI8G", "MH8G", "WC5L"}


def depth_map(rn="r8"):
    rules = {r["product"]: r["settlement"] for r in csv.DictReader(open(ROOT / rn / f"{rn}_settlement_rules.csv"))}
    import re
    memo = {}

    def d(p):
        if p in memo:
            return memo[p]
        r = rules[p]
        memo[p] = 0 if r.strip().upper().startswith("LAST") else 1 + max(d(q) for q in re.findall(r"[A-Z]\d{3}", r))
        return memo[p]
    return {p: d(p) for p in rules}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--bots", default="raj_v3,best_r8_qa3,best_r8,harsh_v1")
    ap.add_argument("--max", type=int, default=30)
    a = ap.parse_args()
    bots = a.bots.split(",")
    ex = importlib.import_module("r8.r8_exchange")
    lim = {p: (float(v["interval_max_long"]), float(v["interval_max_short"])) for p, v in ex.PRODUCT_SPECS.items()}
    dep = depth_map()
    rows = []
    for sd in sorted(Path(a.out).glob("s*"))[: a.max]:
        f = sd / "trades.csv"
        if not f.is_file():
            continue
        t = pd.read_csv(f, usecols=["dealer_id", "counterparty", "customer_id", "product_id", "side", "quantity", "notional",
                                    "position_after", "interval_id"])
        t = t[t.dealer_id.isin(bots)]
        t["sgn"] = np.where(t.side == "BUY", 1.0, -1.0)
        t["pos_before"] = t.position_after - t.sgn * t.quantity
        c = t[t.counterparty != "exchange"].copy()
        c["session"] = sd.name
        rows.append(c)
    c = pd.concat(rows)
    L = np.array([lim[p][0] if s > 0 else lim[p][1] for p, s in zip(c.product_id, c.sgn)])
    c["fill_adds"] = np.sign(c.pos_before) * c.sgn >= 0           # flat or same direction: the fill uses limit room
    c["util_before"] = np.abs(c.pos_before) / np.array([lim[p][0] for p in c.product_id])
    c["ctype"] = np.where(c.customer_id.isin(SMART), "smart", np.where(c.customer_id.isin(DUMB), "dumb", "normal"))
    c["depth"] = c.product_id.map(dep).clip(upper=3)
    n_s = c.session.nunique()
    print(f"{n_s} sessions; customer fills per session per bot\n")
    print("| bot | fills | adding | relief (reduce position) | util before (median) | fills at util >= 0.8 | size 2 / 4 / 10 | smart / normal / dumb | depth 0 / 1 / 2 / 3+ |")
    print("|---|---:|---:|---:|---:|---:|---|---|---|")
    for b in bots:
        x = c[c.dealer_id == b]
        k = len(x) / n_s
        sz = [(x.quantity == q).sum() / n_s for q in (2, 4, 10)]
        ty = [(x.ctype == q).sum() / n_s for q in ("smart", "normal", "dumb")]
        de = [(x.depth == q).sum() / n_s for q in (0, 1, 2, 3)]
        print(f"| {b} | {k:,.0f} | {x.fill_adds.sum() / n_s:,.0f} | {(~x.fill_adds).sum() / n_s:,.0f} | {x.util_before.median():.2f} | "
              f"{(x.util_before >= 0.8).sum() / n_s:,.0f} | {' / '.join(f'{v:,.0f}' for v in sz)} | {' / '.join(f'{v:,.0f}' for v in ty)} | "
              f"{' / '.join(f'{v:,.0f}' for v in de)} |")
    # how full each bot's book is on average (all trades, end of each interval)
    print("\nmedian |position| / interval limit at its customer fills, by product depth:")
    for b in bots:
        x = c[c.dealer_id == b]
        print(f"  {b:12} " + "  ".join(f"d{d}: {x[x.depth == d].util_before.median():.2f}" for d in range(4)))


if __name__ == "__main__":
    main()
