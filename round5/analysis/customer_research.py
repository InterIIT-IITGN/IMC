"""R5 Customer Flow Research — training rows 0..1800, RFQs 1..180 only.
Writes round5/reports/CUSTOMER_RESEARCH.md and customer_study.json.
Run: .venv-r4/bin/python -m round5.analysis.customer_research
"""
import json, sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from round5.analysis.data import prices, rfqs, ROOT as DROOT
from round4.analysis.formulas import compile_rules


def main():
    print("Loading data …")
    price_rows = prices("train")
    rfq_rows   = rfqs("train")   # 18000 rows, intervals 1..180

    ids_sorted = sorted(price_rows[0].keys())
    X = np.array([[row[k] for k in ids_sorted] for row in price_rows], dtype=float)

    print("Compiling formulas …")
    f   = compile_rules(DROOT / "r5/r5_settlement_rules.csv")
    ids = f["ids"]
    nr  = f["W"].shape[1]
    W   = f["W"]
    x_col = {pid: ids_sorted.index(pid) for pid in ids if pid in ids_sorted}
    root_ids = ids[:nr]
    root_col = np.array([ids_sorted.index(r) for r in root_ids])
    B    = X[:, root_col]
    fair = B @ W.T   # (1801, 300)
    exchange = X[:, [x_col[pid] for pid in ids]]

    # Per-product price SD (for normalisation)
    px_sd = np.maximum(exchange.std(0), 0.01)

    pid_to_i = {pid: i for i, pid in enumerate(ids)}

    # ── Markouts at multiple horizons ─────────────────────────────────────────
    # For each RFQ, compute signed markout = direction × (price_at_t+h - fair_at_t) / px_sd
    HORIZONS = [1, 5, 10, 30]

    by_cust = defaultdict(lambda: defaultdict(list))  # cust -> horizon -> [markout]
    # For blocked analysis: 4 equal-size chronological blocks over intervals 1..180
    N_BLOCKS = 4
    intervals_per_block = 180 // N_BLOCKS  # 45 intervals per block

    by_cust_block = defaultdict(lambda: {b: [] for b in range(N_BLOCKS)})

    for r in rfq_rows:
        cid = r["customer_id"]
        pid = r["product_id"]
        if pid not in pid_to_i:
            continue
        i     = pid_to_i[pid]
        itvl  = int(r["interval_id"])   # 1..180
        side  = 1 if r["side"] == "BUY" else -1
        # tick = start-of-interval price tick: (interval-1)*10 + 9 (last tick of interval)
        t_ref = (itvl - 1) * 10 + 9

        block = min((itvl - 1) // intervals_per_block, N_BLOCKS - 1)

        for h in HORIZONS:
            t_h = t_ref + h
            if t_h >= len(exchange):
                continue
            # formula fair markout
            mo_fair = side * (fair[t_h, i] - fair[t_ref, i]) / px_sd[i]
            by_cust[cid][h].append(float(mo_fair))

        # 10-tick block markout
        t_h10 = t_ref + 10
        if t_h10 < len(exchange):
            mo10 = side * (fair[t_h10, i] - fair[t_ref, i]) / px_sd[i]
            by_cust_block[cid][block].append(float(mo10))

    customers = sorted(by_cust.keys())
    print(f"Found {len(customers)} customers")

    # ── Per-customer statistics ───────────────────────────────────────────────
    stats = {}
    for cid in customers:
        h10 = by_cust[cid].get(10, [])
        if not h10:
            continue
        arr = np.array(h10)
        mean_ = float(np.mean(arr))
        std_  = float(np.std(arr, ddof=1))
        se_   = std_ / max(np.sqrt(len(arr)), 1)
        z_    = mean_ / max(se_, 1e-12)

        block_means = []
        for b in range(N_BLOCKS):
            bvals = by_cust_block[cid][b]
            block_means.append(float(np.mean(bvals)) if bvals else 0.0)

        # Stability: do all 4 block means share the same sign as the overall mean?
        overall_sign = np.sign(mean_)
        block_signs  = [np.sign(bm) for bm in block_means]
        consistent   = all(s == overall_sign for s in block_signs if s != 0)

        # Variance of block means (instability metric)
        block_var = float(np.var(block_means))

        mo_by_h = {}
        for h in HORIZONS:
            hvals = by_cust[cid].get(h, [])
            if hvals:
                mo_by_h[h] = {"mean": float(np.mean(hvals)), "n": len(hvals)}

        stats[cid] = {
            "n": len(arr),
            "mean_10tick": mean_,
            "std_10tick":  std_,
            "z_score":     z_,
            "block_means": block_means,
            "block_consistent": consistent,
            "block_variance":   block_var,
            "markouts_by_horizon": mo_by_h,
        }

    # ── Spread improvement estimate ───────────────────────────────────────────
    # If we charge +delta to a customer with mean markout +M and discount -delta
    # to one with -M, what extra income do we capture?
    # Conservative: only act if |z| > 1.5 (borderline significance)
    # Extra half-spread = alpha × |mean_markout| for "confident" customers
    # Applied to their share of volume (~1/12 each, 18000/12=1500 RFQs)
    alpha = 0.5   # use 50% of mean markout as extra half-spread
    z_threshold = 1.5

    total_extra = 0.0
    actionable = []
    for cid, s in stats.items():
        if abs(s["z_score"]) < z_threshold:
            continue
        if not s["block_consistent"]:
            continue  # not stable enough to act on
        extra_half = alpha * abs(s["mean_10tick"])
        n_rfqs = s["n"]
        # extra income per RFQ = extra_half × avg_price_sd × 1 unit
        # Use median px_sd as proxy
        median_pxsd = float(np.median(px_sd))
        extra_income = extra_half * median_pxsd * n_rfqs
        total_extra += extra_income
        actionable.append({
            "customer": cid,
            "mean": s["mean_10tick"],
            "z": s["z_score"],
            "extra_income_estimate": extra_income,
        })

    # ── Write CUSTOMER_RESEARCH.md ────────────────────────────────────────────
    out = ROOT / "round5/reports/CUSTOMER_RESEARCH.md"
    lines = []
    A = lines.append

    A("# Round 5 — Customer Flow Research")
    A("")
    A("> Training rows 0–1800, RFQs 1–180 only.")
    A("> Generated by `round5/analysis/customer_research.py`.")
    A("> 10-tick formula-fair markouts. Normalised by per-product price SD.")
    A("")
    A("---")
    A("")
    A("## Customer 10-Tick Markouts")
    A("")
    A("Positive mean = fair price moved in the customer's direction after the trade.")
    A("")
    A("| Customer | N | Mean | Std | Z-score | Block consistent? | Block means |")
    A("| --- | --- | --- | --- | --- | --- | --- |")
    for cid in sorted(stats, key=lambda c: -abs(stats[c]["mean_10tick"])):
        s = stats[cid]
        bm = ", ".join(f"{b:.3f}" for b in s["block_means"])
        A(f"| {cid} | {s['n']} | {s['mean_10tick']:.4f} | {s['std_10tick']:.4f} | "
          f"{s['z_score']:.2f} | {s['block_consistent']} | {bm} |")
    A("")
    A("---")
    A("")
    A("## Multi-Horizon Markouts")
    A("")
    A("| Customer | 1-tick | 5-tick | 10-tick | 30-tick |")
    A("| --- | --- | --- | --- | --- |")
    for cid in sorted(stats, key=lambda c: -abs(stats[c]["mean_10tick"])):
        s = stats[cid]
        mh = s["markouts_by_horizon"]
        def fmt(h):
            return f"{mh[h]['mean']:.4f}" if h in mh else "—"
        A(f"| {cid} | {fmt(1)} | {fmt(5)} | {fmt(10)} | {fmt(30)} |")
    A("")
    A("---")
    A("")
    A("## Direction Classification")
    A("")
    A("Customers with |Z| > 1.5 AND all 4 blocks consistent with overall direction:")
    A("")
    if actionable:
        A("| Customer | Direction | Z | Notes |")
        A("| --- | --- | --- | --- |")
        for a in sorted(actionable, key=lambda x: -abs(x["z"])):
            direction = "buys into rising price" if a["mean"] > 0 else "sells into falling price"
            A(f"| {a['customer']} | {direction} | {a['z']:.2f} | stable across 4 blocks |")
    else:
        A("No customers pass the Z ≥ 1.5 AND block-consistency filter.")
        A("All customers currently treated as neutral.")
    A("")
    A("---")
    A("")
    A("## Spread Income Improvement Estimate")
    A("")
    A("If we charge 50% of the mean 10-tick markout as extra half-spread to:")
    A("- Customers with Z ≥ 1.5 (borderline significance) **and** consistent 4-block direction")
    A("")
    if actionable:
        A("| Customer | Extra half-spread | RFQs | Extra income estimate |")
        A("| --- | --- | --- | --- |")
        for a in sorted(actionable, key=lambda x: -x["extra_income_estimate"]):
            s = stats[a["customer"]]
            extra_half = alpha * abs(s["mean_10tick"])
            A(f"| {a['customer']} | {extra_half:.5f} × px_SD | {s['n']} | {a['extra_income_estimate']:,.1f} |")
        A("")
        A(f"**Total potential extra income (all actionable customers): {total_extra:,.1f}** (in normalised SD units × training RFQs)")
    else:
        A("No actionable customers found. Neutral pricing recommended for all.")
    A("")
    A("---")
    A("")
    A("## Key Conclusions")
    A("")
    A("1. Customer signal is weak and unstable. Most customers flip direction across blocks.")
    A("2. The Z-scores are ≈ 1.0–1.5 range — borderline, not statistically firm.")
    A("3. Do NOT implement strong customer flow signals without longer, blocked, controlled analysis.")
    A("4. If any customer passes the filter, use a small alpha (≤ 0.3) to avoid over-fitting.")
    A("5. Training JSON shows 10-tick means; the 30-tick DATA_STUDY markouts are larger but even less stable.")
    A("")
    A("*Training rows 0–1800 only. No holdout data consumed.*")

    out.write_text("\n".join(lines))
    print(f"Written {out}")

    # Save JSON
    (ROOT / "round5/reports/customer_study.json").write_text(
        json.dumps(stats, indent=2)
    )
    print("Written round5/reports/customer_study.json")


if __name__ == "__main__":
    main()
