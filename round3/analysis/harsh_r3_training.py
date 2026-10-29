"""Training-only diagnostics; no saved evaluation/test data is read."""
import csv
import json
import math
from pathlib import Path
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from round3.strategies.harsh_r3_v1 import Dealer


def main():
    prices = list(csv.DictReader((ROOT / "r3/r3_data.csv").open()))
    rfqs = list(csv.DictReader((ROOT / "r3/r3_rfqs.csv").open()))
    x = {k: np.array([float(r[k]) for r in prices]) for k in "ABC"}
    f = dict(x, C=x["A"] + x["B"])
    result = {"sources": ["r3/r3_data.csv", "r3/r3_rfqs.csv"], "rows": len(prices), "rfqs": len(rfqs)}
    result["variance_ratios"] = {k: {h: float(np.var(np.log(x[k][h:] / x[k][:-h])) /
                                                       (h * np.var(np.diff(np.log(x[k])))))
                                          for h in (10, 50, 100, 200)} for k in "AB"}
    gap = x["C"] - f["C"]
    result["gap"] = dict(mean=float(gap.mean()), sd=float(gap.std()), phi=float(np.corrcoef(gap[:-1], gap[1:])[0, 1]))
    result["customers"] = {}
    # Divide into disjoint 100-tick blocks. Average signed markouts inside a
    # block before forming SE; overlapping RFQs are not independent samples.
    for cid in sorted({r["customer_id"] for r in rfqs}):
        halves = []
        for lo, hi in ((0, 1500), (1500, 3000)):
            blocks = {}
            for r in rfqs:
                t = (int(r["interval_id"]) - 1) * 10 + 9
                if r["customer_id"] != cid or t < lo or t + 100 >= hi:
                    continue
                move = (1 if r["side"] == "BUY" else -1) * (f[r["product_id"]][t + 100] - f[r["product_id"]][t])
                blocks.setdefault(t // 100, []).append(float(move))
            means = [st.mean(v) for v in blocks.values()]
            halves.append(dict(mean=st.mean(means), blocks=len(means),
                               block_se=st.stdev(means) / math.sqrt(len(means))))
        result["customers"][cid] = halves
    # Compare causal price-only books on disjoint training windows, never
    # handing future rows or future flow to Dealer. This is not an OOS claim.
    specs = {k: dict(interval_max_long=v, interval_max_short=v, max_long=v / 2, max_short=v / 2,
                     tick_size=.01, lot_size=1, fee_per_unit=.02 if k == "C" else .01)
             for k, v in (("A", 100), ("B", 100), ("C", 50))}
    result["training_books"] = []
    for hl in (10, 20, 35, 50, 75):
        for cb in (0.0, 1.0):
            pnl = []
            for start in range(0, len(prices) - 104, 104):
                bot = Dealer(mom_hl=hl, mom_sat=.05, c_book=cb, flow_w=0.0)
                pos, cash = dict.fromkeys("ABC", 0.0), 0.0
                for t in range(104):
                    px = {k: float(x[k][start + t]) for k in "ABC"}
                    m = dict(prices=px, price_version=t + 1, closing=t >= 100, products=specs)
                    for k, side, q in bot.hedge(m, dict(positions=pos)):
                        s = 1 if side == "BUY" else -1
                        cash -= s * q * px[k] + q * specs[k]["fee_per_unit"]
                        pos[k] += s * q
                pnl.append(cash + pos["A"] * px["A"] + pos["B"] * px["B"] + pos["C"] * (px["A"] + px["B"]))
            result["training_books"].append(dict(hl=hl, c_book=cb, n=len(pnl), avg=st.mean(pnl),
                                                se=st.stdev(pnl) / math.sqrt(len(pnl))))
    target = ROOT / "out/harsh_r3/training.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
