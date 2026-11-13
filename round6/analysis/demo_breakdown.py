"""PnL breakdown of an organisers' demo session (kit/run_demo.py --output DIR), per dealer.

    python round6/analysis/demo_breakdown.py DIR

Splits each dealer's PnL into customer and exchange trades, each marked to the settlement prices:
    customer edge   sum over customer fills of (fill price - reference price at the fill) in the dealer's favour
    customer carry  what those fills' positions then made from the reference price to settlement
    exchange        exchange trades marked to settlement (alpha book, hedges, fades), before fees
    fees, penalties from results.json
Also: exchange trades by price-version row (row 0 = the first price of an interval) and by product type.
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path


def main(folder):
    folder = Path(folder)
    res = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    settle = res["prices"]
    out = defaultdict(lambda: defaultdict(float))
    with open(folder / "trades.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = r["dealer_id"]; q = float(r["quantity"]); px = float(r["price"]); ref = float(r["reference_price"])
            s = 1.0 if r["side"] == "BUY" else -1.0
            st = settle[r["product_id"]]
            o = out[d]
            if r["counterparty"] == "customer":
                o["cust_edge"] += -s * (px - ref) * q
                o["cust_carry"] += s * (st - ref) * q
                o["cust_n"] += 1
                o["cust_notional"] += q * px
            else:
                o["ex_pnl"] += s * (st - px) * q
                o["ex_slip"] += -s * (px - ref) * q          # vs the published price before the trade
                o["ex_n"] += 1
                o["ex_units"] += q
    for d, r in sorted(res["results"].items()):
        o = out[d]
        print(f"{d}: pnl {r['pnl']:+10.0f} | customer {o['cust_n']:6.0f} fills, notional {o['cust_notional']:10.0f}, "
              f"edge {o['cust_edge']:+9.0f}, carry {o['cust_carry']:+9.0f} | exchange {o['ex_n']:6.0f} trades "
              f"{o['ex_units']:8.0f} units, pnl {o['ex_pnl']:+9.0f} (slippage {o['ex_slip']:+8.0f}) | "
              f"fees {r['fees_paid']:7.0f} penalties {r['penalties_paid']:7.0f}")


if __name__ == "__main__":
    main(sys.argv[1])
