"""Export N synthetic 400-interval sessions in the kit's file format, for the organisers' demo exchange (real-time race).

    python round7/perf/export_synth400.py --blocks 6 --out round7/results/rt_synth400

Same generator as the sim tests (fitted on the TRAIN half, intervals 1-150 only; the customers' true accuracies are the train
roster; events not foreseen by customers). Each block writes r7_data.csv (all rows, 4,074 >= the 4,015 a 400-interval session
needs), r7_rfqs.csv (up to 280 RFQs per interval) and r7_events.csv, with the same headers as r7/.
The real history has only 3,001 rows (~298 intervals), so a 400-interval real-time session cannot be replayed from it.
"""
import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "round7" / "analysis"))
import holdout as HO  # noqa: E402
from round6.sim.market6 import synth_session  # noqa: E402

N_INT = 400


def export(Kt, K, roster, seed, out):
    S = synth_session(Kt, N_INT, seed, roster=roster, horizon=HO.HOR, rfq_max=K.rfq_max, event_informed=False)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "r7_data.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "round", "price_version"] + list(Kt.products))
        for i, row in enumerate(S.fair):
            w.writerow([0.5 * i, i // 10 + 1, i + 1] + [f"{v:.4f}" for v in row])
    n_rfq = 0
    with open(out / "r7_rfqs.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["interval_id", "order_id", "customer_id", "product_id", "side", "quantity"])
        for k in range(1, N_INT + 1):
            for o in S.orders[k]:
                w.writerow([k, o["order_id"], o["customer_id"], o["product_id"], o["side"], int(o["quantity"])]); n_rfq += 1
    with open(out / "r7_events.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["product_id", "first_interval", "last_interval", "mean_abs_pct", "interval", "pct"])
        for e in S.events:
            p = e["public"]
            w.writerow([p["product_id"], p["first_interval"], p["last_interval"], p["mean_abs_pct"], e["interval"], round(e["x"], 4)])
    return len(S.fair), n_rfq, len(S.events)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks", type=int, default=6); ap.add_argument("--seed", type=int, default=7000)
    ap.add_argument("--out", default="round7/results/rt_synth400")
    a = ap.parse_args()
    K, Kt, H, roster = HO.setup()
    for b in range(a.blocks):
        rows, n_rfq, n_ev = export(Kt, K, roster, a.seed + b, ROOT / a.out / f"block{b:02d}")
        print(f"block{b:02d}: seed {a.seed + b}, {rows} rows, {n_rfq} RFQs, {n_ev} events", flush=True)
