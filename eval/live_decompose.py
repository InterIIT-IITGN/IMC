"""Decompose each dealer's PnL in a live session folder (results.json + trades.csv).

    python eval/live_decompose.py RUN_DIR --names a,b,c   (names in dealer_1.. order)
Components (all marked to the settlement prices in results.json):
  edge       customer markup vs the reference (matching) price
  cust_move  customer inventory carried from the matching price to settlement
  exch       exchange trades carried to settlement (hedging + pair trading), before fees
  fees       exchange fees
  pnl        total (= edge + cust_move + exch - fees, up to penalties)
Also: exchange trades, exchange notional, customer fills and exchange notional per customer notional.
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path


def decompose(run_dir):
    run = Path(run_dir)
    res = json.loads((run / "results.json").read_text())
    fin = res["prices"]
    agg = defaultdict(lambda: defaultdict(float))
    for t in csv.DictReader(open(run / "trades.csv", newline="")):
        d = agg[t["dealer_id"]]
        s = 1.0 if t["side"] == "BUY" else -1.0
        q, p, ref = float(t["quantity"]), float(t["price"]), float(t["reference_price"])
        move = s * q * (fin[t["product_id"]] - p)
        if t["counterparty"] == "customer":
            d["edge"] += s * q * (ref - p)
            d["cust_move"] += s * q * (fin[t["product_id"]] - ref)
            d["fills"] += 1
            d["cust_notional"] += q * p
        else:
            d["exch"] += move
            d["exch_trades"] += 1
            d["exch_notional"] += q * p
        d["fees"] += float(t["fee"])
    out = {}
    for dealer, r in res["results"].items():
        d = agg[dealer]
        out[dealer] = {"pnl": r["pnl"], "edge": d["edge"], "cust_move": d["cust_move"], "exch": d["exch"],
                       "fees": d["fees"], "fills": d["fills"], "exch_trades": d["exch_trades"],
                       "turnover": d["exch_notional"] / d["cust_notional"] if d["cust_notional"] else 0.0}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--names", default="")
    a = ap.parse_args()
    names = a.names.split(",") if a.names else []
    out = decompose(a.run_dir)
    print("| dealer | PnL | edge | customer inventory move | exchange trades P&L | fees | fills | exch trades | exch/cust notional |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for i in range(1, len(out) + 1):
        k = f"dealer_{i}"
        if k not in out:
            continue
        r = out[k]
        n = names[i - 1] if i - 1 < len(names) else k
        print(f"| {n} | {r['pnl']:+.2f} | {r['edge']:+.2f} | {r['cust_move']:+.2f} | {r['exch']:+.2f} | {r['fees']:.2f} | "
              f"{r['fills']:.0f} | {r['exch_trades']:.0f} | {r['turnover']:.1f} |")


if __name__ == "__main__":
    main()
