"""Write synthetic R6 sessions as kit-format files (data / rfqs / events) so the OFFICIAL demo engine can replay them.

    python -m round6.sim.export_synth --seeds 101,102,103 --out round6/results/synth_data

Prices: independent legs Gaussian log walks with the history's per-product vol, formula products with fitted AR gaps,
announced events baked in. Customers: the real roster with the real accuracies on the sign of the 5-interval fair
move, event jumps NOT foreseen (organisers' live facts), 0-300 RFQs per interval, sizes 2/4/10.
"""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round6.sim.kit6 import load_kit  # noqa: E402
from round6.sim.market6 import synth_session  # noqa: E402


def export(K, seed, out, n_int=292, **kw):
    S = synth_session(K, n_int, seed, event_informed=False, **kw)
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    P = S.fair[:3001]
    with open(out / "data.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "round", "price_version"] + list(K.products))
        for i, row in enumerate(P):
            w.writerow([0.5 * i, i // 10 + 1, i + 1] + [f"{v:.4f}" for v in row])
    with open(out / "rfqs.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["interval_id", "order_id", "customer_id", "product_id", "side", "quantity"])
        for k in range(1, n_int + 1):
            for o in S.orders[k]:
                w.writerow([k, o["order_id"], o["customer_id"], o["product_id"], o["side"], int(o["quantity"])])
    with open(out / "events.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["product_id", "first_interval", "last_interval", "mean_abs_pct", "interval", "pct"])
        for e in S.events:
            p = e["public"]
            w.writerow([p["product_id"], p["first_interval"], p["last_interval"], p["mean_abs_pct"], e["interval"], round(e["x"], 4)])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="101,102,103")
    ap.add_argument("--out", default="round6/results/synth_data")
    a = ap.parse_args()
    K = load_kit()
    for s in [int(x) for x in a.seeds.split(",")]:
        export(K, s, ROOT / a.out / f"seed{s}")
        print("wrote seed", s)
