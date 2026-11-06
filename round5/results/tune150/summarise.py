"""Summarise the live-spec tuning grids: per strategy, mean points over sources x rival arb 1.0/1.506/2.4/3.2; best vs defaults."""
import json, sys
import pandas as pd
GRIDS = {"kalp": ["lam_o", "lam_v", "budget_frac"], "harshA": ["lam_o", "lam_v_bps", "spend_frac"],
         "harshB": ["lam_o", "lam_v_bps", "spend_frac"], "bhavay": ["th", "spend_frac"], "raj": ["subsidy_volume", "spend_fraction"]}
DEFAULTS = {"kalp": (30, 3750, 0.3), "harshA": (70, 25, 0.25), "harshB": (70, 40, 0.30), "bhavay": (0.6, 0.45), "raj": (0.4, 0.4)}
best = {}
for g, k in GRIDS.items():
    try:
        D = pd.read_csv(f"round5/results/tune150/{g}.csv")
    except FileNotFoundError:
        print(g, "not done"); continue
    pc = ["points@1.0", "points@1.506", "points@2.4", "points@3.2"]
    D["pts"] = D[pc].mean(1)
    t = D.pivot_table(index=k, columns="source", values="pts")
    t["mean"] = t.mean(1); t["min_cell"] = D.groupby(k)[pc].min().min(1)
    t["pnl"] = D.groupby(k).pnl.mean()
    t = t.sort_values("mean", ascending=False)
    print(f"\n### {g} (top 5; defaults {DEFAULTS[g]})"); print(t.head(5).round(0).to_string())
    b = t.index[0]; best[g] = {kk: float(v) for kk, v in zip(k, b if isinstance(b, tuple) else (b,))}
print("\nBEST", json.dumps(best))
json.dump(best, open("round5/results/tune150/best.json", "w"))
