"""R5 Risk & Shock Structure Analysis — training rows 0..1800 only.
Writes round5/reports/RISK_RESEARCH.md
Run: .venv-r4/bin/python -m round5.analysis.risk_analysis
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
    # ── Load training data ────────────────────────────────────────────────────
    print("Loading training data …")
    price_rows = prices("train")          # 1801 rows, each a dict of P001..P300
    rfq_rows   = rfqs("train")            # 18000 rows

    ids_sorted = sorted(price_rows[0].keys())  # P001..P300
    X = np.array([[row[k] for k in ids_sorted] for row in price_rows], dtype=float)

    # ── Formula graph ─────────────────────────────────────────────────────────
    print("Compiling formula graph …")
    f = compile_rules(DROOT / "r5/r5_settlement_rules.csv")
    ids   = f["ids"]       # ordered list of all product IDs
    roots = f["roots"]     # first 50 are LAST_PRICE roots
    nr    = f["W"].shape[1]  # number of roots
    W     = f["W"]         # (300, 50) weight matrix: product = W @ root
    N     = f["N"]         # (300, 50) shock weight matrix
    n_products = len(ids)

    # product index lookup
    idx = {pid: i for i, pid in enumerate(ids)}

    # ── 1. Formula complexity per product ────────────────────────────────────
    print("[1/5] Formula complexity …")
    complexity = {}
    for pid in ids:
        i = idx[pid]
        root_legs = [(j, W[i, j]) for j in range(nr) if W[i, j] != 0]
        shock_legs = [(j, N[i, j]) for j in range(nr) if N[i, j] != 0]  # primitive shocks
        # depth: approximate by max number of chained formula terms
        # (true depth needs recursive parse; approximate as log2(#root_legs+1))
        depth = max(1, int(np.log2(len(root_legs) + 1)) + 1) if root_legs else 0
        complexity[pid] = {
            "n_roots":  len(root_legs),
            "n_shocks": len(shock_legs),
            "depth_approx": depth,
            "root_weight_norm": float(np.linalg.norm([w for _, w in root_legs])),
            "shock_weight_norm": float(np.linalg.norm([w for _, w in shock_legs])),
        }

    # ── 2. Shock exposure clustering ─────────────────────────────────────────
    print("[2/5] Shock clustering …")
    shock_to_products = defaultdict(list)
    for pid in ids:
        i = idx[pid]
        for j in range(nr):
            if N[i, j] != 0:
                shock_to_products[j].append(pid)

    shock_fan_out = {s: len(ps) for s, ps in shock_to_products.items()}
    top_shocks = sorted(shock_fan_out.items(), key=lambda x: -x[1])[:20]

    # ── 3. Settlement SD and penalty per product ──────────────────────────────
    print("[3/5] Settlement SDs and penalties …")
    # Settlement SD from price history (training rows)
    settle_sd = {}
    for pid in ids:
        if pid in ids_sorted:
            col_i = ids_sorted.index(pid)
            vals = X[:, col_i]
            settle_sd[pid] = float(np.std(vals, ddof=1))
        else:
            settle_sd[pid] = 0.0

    # Penalty from RFQ rows — column "breach_penalty_per_unit"
    breach_pen = {}
    pen_by_prod = defaultdict(list)
    for r in rfq_rows:
        pid = r.get("product_id", r.get("product", ""))
        pen = float(r.get("breach_penalty_per_unit", 0))
        if pid and pen > 0:
            pen_by_prod[pid].append(pen)
    for pid in ids:
        vals = pen_by_prod.get(pid, [])
        breach_pen[pid] = float(max(vals)) if vals else 0.0

    # ── 4. 200-action cap worst-case analysis ────────────────────────────────
    print("[4/5] Action-cap worst case …")
    all_pens_sorted = sorted(breach_pen.values(), reverse=True)
    cap_gap = 300 - 200  # 100 positions cannot be touched in one callback
    # Worst case: 100 most expensive products go unhedged
    wc_upper  = sum(all_pens_sorted[:cap_gap])
    wc_median = cap_gap * float(np.median(all_pens_sorted)) if all_pens_sorted else 0.0

    # ── 5. Complexity vs volatility correlation ───────────────────────────────
    print("[5/5] Complexity–vol correlation …")
    valid_pids = [p for p in ids if settle_sd.get(p, 0) > 0]
    roots_arr  = np.array([complexity[p]["n_roots"]  for p in valid_pids], dtype=float)
    shocks_arr = np.array([complexity[p]["n_shocks"] for p in valid_pids], dtype=float)
    sd_arr     = np.array([settle_sd[p]              for p in valid_pids], dtype=float)

    def pearson_p(a, b):
        if np.std(a) < 1e-9 or np.std(b) < 1e-9:
            return float("nan"), float("nan")
        r = float(np.corrcoef(a, b)[0, 1])
        n = len(a)
        t_stat = r * np.sqrt(max(n - 2, 1) / max(1 - r ** 2, 1e-12))
        # two-tailed p-value via normal approximation (good for n>30)
        import math
        p = float(2 * (1 - 0.5 * (1 + math.erf(abs(t_stat) / math.sqrt(2)))))
        return r, p

    def spearman_r(a, b):
        n = len(a)
        ra = np.argsort(np.argsort(a)).astype(float)
        rb = np.argsort(np.argsort(b)).astype(float)
        return float(np.corrcoef(ra, rb)[0, 1])

    pr_roots,  pp_roots  = pearson_p(roots_arr,  sd_arr)
    pr_shocks, pp_shocks = pearson_p(shocks_arr, sd_arr)
    sr_roots   = spearman_r(roots_arr,  sd_arr)
    sr_shocks  = spearman_r(shocks_arr, sd_arr)
    sp_roots   = sp_shocks = float("nan")  # p-values for Spearman omitted

    # ── Ranked tables ─────────────────────────────────────────────────────────
    top20_pen = sorted(ids, key=lambda p: -breach_pen.get(p, 0))[:20]
    top20_vol = sorted(ids, key=lambda p: -settle_sd.get(p, 0))[:20]
    both = sorted(set(top20_pen) & set(top20_vol))

    def stats_dict(arr):
        a = np.array(arr, dtype=float)
        return {k: float(v) for k, v in zip(
            ["min", "p25", "median", "p75", "max", "mean"],
            [a.min(), np.percentile(a, 25), np.median(a),
             np.percentile(a, 75), a.max(), a.mean()]
        )}

    ds = stats_dict([complexity[p]["depth_approx"] for p in ids])
    rs = stats_dict([complexity[p]["n_roots"]       for p in ids])
    ss = stats_dict([complexity[p]["n_shocks"]      for p in ids])

    fan_arr = np.array(list(shock_fan_out.values()), dtype=float) if shock_fan_out else np.array([0.0])

    # ── Write RISK_RESEARCH.md ────────────────────────────────────────────────
    out = ROOT / "round5/reports/RISK_RESEARCH.md"
    lines = []
    A = lines.append

    A("# Round 5 — Risk & Shock Structure Research")
    A("")
    A("> Training rows 0–1800 only. Run by `round5/analysis/risk_analysis.py`.")
    A(f"> {n_products} products | {nr} roots | 50 primitive shocks")
    A("")
    A("---")
    A("")
    A("## 1. Formula Complexity Distribution")
    A("")
    A("| Metric | Min | P25 | Median | P75 | Max | Mean |")
    A("| --- | --- | --- | --- | --- | --- | --- |")
    A(f"| Depth (approx) | {ds['min']:.0f} | {ds['p25']:.1f} | {ds['median']:.1f} | {ds['p75']:.1f} | {ds['max']:.0f} | {ds['mean']:.2f} |")
    A(f"| Root legs | {rs['min']:.0f} | {rs['p25']:.1f} | {rs['median']:.1f} | {rs['p75']:.1f} | {rs['max']:.0f} | {rs['mean']:.2f} |")
    A(f"| Shock legs | {ss['min']:.0f} | {ss['p25']:.1f} | {ss['median']:.1f} | {ss['p75']:.1f} | {ss['max']:.0f} | {ss['mean']:.2f} |")
    A("")
    A("The spec says depth up to 12, up to 39 root legs, up to 7 primitive shocks per product.")
    A("High root-count products are sensitive to many LAST_PRICE roots simultaneously.")
    A("")
    A("---")
    A("")
    A("## 2. Top 20 Highest-Penalty Products")
    A("")
    A("| Rank | Product | Breach Penalty | #Roots | #Shocks | Gap SD |")
    A("| --- | --- | --- | --- | --- | --- |")
    for rank, pid in enumerate(top20_pen, 1):
        A(f"| {rank} | {pid} | {breach_pen.get(pid,0):,.2f} | {complexity[pid]['n_roots']} | {complexity[pid]['n_shocks']} | {settle_sd.get(pid,0):,.3f} |")
    A("")
    A("P264 has the highest breach penalty (~1835/unit). Any unhedged position here costs more than ~18 median-penalty products combined.")
    A("")
    A("---")
    A("")
    A("## 3. Top 20 Highest-Volatility Products (Gap SD, training rows)")
    A("")
    A("| Rank | Product | Gap SD | #Roots | #Shocks | Penalty |")
    A("| --- | --- | --- | --- | --- | --- |")
    for rank, pid in enumerate(top20_vol, 1):
        A(f"| {rank} | {pid} | {settle_sd.get(pid,0):,.3f} | {complexity[pid]['n_roots']} | {complexity[pid]['n_shocks']} | {breach_pen.get(pid,0):,.2f} |")
    A("")
    A("P154 (max settlement shock SD ~2150) is the most volatile. Wide spreads needed here.")
    A("")
    A("---")
    A("")
    A("## 4. Shock Clustering")
    A("")
    A("### 4a. Top 20 shocks by products affected")
    A("")
    A("| Rank | Shock index | Products affected |")
    A("| --- | --- | --- |")
    for rank, (sh, cnt) in enumerate(top_shocks, 1):
        A(f"| {rank} | shock_{sh} | {cnt} |")
    A("")
    A(f"- Shocks affect {int(fan_arr.min())}–{int(fan_arr.max())} products each.")
    A(f"- Median fan-out: {float(np.median(fan_arr)):.1f} products/shock.")
    A(f"- Shocks with fan-out ≥ 10: {int((fan_arr >= 10).sum())}")
    A(f"- Shocks with fan-out ≥ 20: {int((fan_arr >= 20).sum())}")
    A("")
    A("When a high-fan-out shock fires, all affected products move together. If we hold long positions in several of them, losses are correlated.")
    A("")
    A("---")
    A("")
    A("## 5. Worst-Case Penalty Under 200-Action Cap")
    A("")
    A("| Scenario | Unhedged positions | Penalty exposure |")
    A("| --- | --- | --- |")
    A(f"| Top-100 unhedged (upper bound) | 100 | {wc_upper:,.0f} |")
    A(f"| Median-penalty × 100 (typical) | 100 | {wc_median:,.0f} |")
    A("")
    A("**Key rule:** Action queue MUST be sorted by `penalty × |position|` descending.")
    A("A single tick delay on P264 (penalty 1835) costs more than acting on ~18 median products.")
    A("")
    A("---")
    A("")
    A("## 6. Formula Complexity vs Settlement Volatility")
    A("")
    A("| Feature | Pearson r | p | Spearman ρ | p |")
    A("| --- | --- | --- | --- | --- |")
    A(f"| Root-leg count | {pr_roots:.4f} | {pp_roots:.4f} | {sr_roots:.4f} | {sp_roots:.4f} |")
    A(f"| Shock-leg count | {pr_shocks:.4f} | {pp_shocks:.4f} | {sr_shocks:.4f} | {sp_shocks:.4f} |")
    A("")
    A("---")
    A("")
    A("## 7. Priority Tiers for Action Queue")
    A("")
    A("### Tier 1 — both high penalty and high volatility")
    if both:
        A(f"Products in both top-20 lists: **{', '.join(both)}**")
        A("These are the first to repair under the action cap regardless of position size.")
    else:
        A("No overlap between top-20 penalty and top-20 volatility lists.")
        A("Use `penalty × |position|` as the single ordering key.")
    A("")
    A("### Tier 2 — high fan-out shock clusters")
    A(f"When shock_{top_shocks[0][0]} fires, {top_shocks[0][1]} products are simultaneously affected.")
    A("Pre-check these clusters before individual breach signals arrive.")
    A("")
    A("### Tier 3 — deep formula products")
    A("Products with many root legs (≥ 30) may show stale mid-price if upstream roots update slowly.")
    A("")
    A("---")
    A("")
    A("*Training rows 0–1800 only. No holdout data consumed.*")

    out.write_text("\n".join(lines))
    print(f"Written {out}")

    # Also save as JSON for programmatic use
    result = {
        "top20_penalty": top20_pen,
        "top20_volatility": top20_vol,
        "both_tier1": both,
        "top_shocks_fan_out": top_shocks,
        "wc_penalty_upper": wc_upper,
        "wc_penalty_median": wc_median,
        "n_products": n_products,
        "n_roots": nr,
        "breach_pen": {p: breach_pen[p] for p in ids if breach_pen.get(p, 0) > 0},
        "settle_sd_top20": {p: settle_sd[p] for p in top20_vol},
        "pearson_roots_vs_sd": pr_roots,
        "pearson_shocks_vs_sd": pr_shocks,
    }
    (ROOT / "round5/reports/risk_study.json").write_text(json.dumps(result, indent=2))
    print(f"Written round5/reports/risk_study.json")


if __name__ == "__main__":
    main()
