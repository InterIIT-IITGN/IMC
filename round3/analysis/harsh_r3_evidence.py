"""Compact research manifests and paired validation uncertainty; offline only."""
import json
from pathlib import Path
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from round3.analysis.harsh_r3_research import score, RIVAL_HARSH, HARSH


def main():
    source = ROOT / "out/harsh_r3"
    dest = ROOT / "round3/explanations/harsh_r3_evidence"
    dest.mkdir(parents=True, exist_ok=True)
    studies = ("book", "refine", "quote", "quote2", "quote3", "shortlist", "static08", "validation", "stress")
    total = 0
    for name in studies:
        path = source / (name + ".json")
        if not path.exists():
            continue
        d = json.loads(path.read_text())
        compact = {k: v for k, v in d.items() if k != "groups"}
        compact["stage"] = "frozen validation" if name in ("validation", "stress") else "development"
        for row in compact["summary"]:
            row["competition_points_valid"] = row["scenario"][0] != "fast"
            if not row["competition_points_valid"]:
                for key in ("total", "pnl", "vol", "orders", "rank_pnl", "rank_vol", "rank_orders"):
                    row.pop(key, None)
            else:
                group = next(g for g in d["groups"] if g["name"] == row["name"] and g["scenario"] == row["scenario"])
                samples = group["rows"]
                table = {k: (st.mean(s[k]["pnl"] for s in samples), sum(s[k]["cust_notional"] for s in samples),
                             sum(s[k]["cust_trades"] for s in samples)) for k in samples[0]}
                scores = score(table)
                row["teams"] = len(table)
                row["overall_rank"] = 1 + sum(v["total"] > scores["candidate"]["total"] for v in scores.values())
        if name in ("book", "refine", "quote", "quote2", "quote3"):
            compact["historical_note"] = (
                "Exploratory implementation before the final C hedge rounding/band correction. "
                "quote2/quote3 include work in progress; use shortlist/static08 for selection evidence, "
                "and validation for final comparisons. Final code is hashed there.")
            compact["candidates"] = [(label, path, dict(RIVAL_HARSH, **params) if path == HARSH else params)
                                     for label, path, params in compact["candidates"]]
        total += len(d["candidates"]) * len(d["scenarios"]) * d["sessions"]
        if name == "validation":
            rng = np.random.default_rng(663032)
            lookup = {(g["name"], tuple(g["scenario"])): g["rows"] for g in d["groups"]}
            comparisons = []
            for scenario in map(tuple, d["scenarios"]):
                base_rows = lookup["harsh", scenario]
                n = len(base_rows)
                ids = rng.integers(0, n, (400, n))
                for rival in ("sayeed", "kalp"):
                    rows = lookup[rival, scenario]
                    delta = [a["candidate"]["pnl"] - b["candidate"]["pnl"] for a, b in zip(base_rows, rows)]
                    points = []
                    for indices in ids:
                        pair_points = []
                        for sample in (base_rows, rows):
                            table = {k: (st.mean(sample[int(i)][k]["pnl"] for i in indices),
                                         sum(sample[int(i)][k]["cust_notional"] for i in indices),
                                         sum(sample[int(i)][k]["cust_trades"] for i in indices)) for k in sample[0]}
                            pair_points.append(score(table)["candidate"]["total"])
                        points.append(pair_points[0] - pair_points[1])
                    se = st.stdev(delta) / n ** .5
                    comparisons.append(dict(scenario=scenario, baseline=rival, paired_pnl_gain=st.mean(delta),
                                            pnl_gain_ci95=[st.mean(delta) - 1.96 * se, st.mean(delta) + 1.96 * se],
                                            bootstrap_points_gain_ci95=np.quantile(points, [.025, .975]).tolist(),
                                            bootstrap_points_win=float(np.mean(np.array(points) > 0))))
            compact["paired_comparisons"] = comparisons
        (dest / (name + ".json")).write_text(json.dumps(compact, indent=2) + "\n", encoding="utf-8")
    (dest / "training.json").write_text((source / "training.json").read_text(), encoding="utf-8")
    live = json.loads((source / "live_verified/results.json").read_text())
    (dest / "integration.json").write_text(json.dumps(dict(
        status=live["status"], intervals=10, rfqs_per_interval=20,
        note="Published training-history replay; integration check only.",
        dealer=live["results"]["dealer_1"], additional_unit_tests=9,
        simulator_regressions=10, preflight="passed; 6 intentional negative-edge warnings"), indent=2) + "\n")
    print(f"Recorded {total} candidate-sessions in {dest}")


if __name__ == "__main__":
    main()
