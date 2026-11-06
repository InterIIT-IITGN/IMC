"""Grid / random search over a bot's constructor parameters in the fast simulator (paired seeds for every point).

    python round5/sim/grid.py BOT --grid '{"a":[0,1,2],"b":[0,0.25,0.5]}' --source replay,synth --sessions 16 \
        --fixed '{"hedge_ratio":0}' --opts '{"no_rfq":true}' --objective pnl --out round5/results/stage1.csv
    --random N samples N points uniformly from the grid instead of the full product.
Objectives: pnl (mean PnL), sharpe (mean / sd), points (mean points at arb_mult 1.506), points_worst (min over
arb_mults in --opts and over sources). Results are written as CSV (one row per point x source) and the top rows printed.
"""
import argparse
import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round5.sim.run import evaluate  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bot")
    ap.add_argument("--grid", required=True)
    ap.add_argument("--fixed", default="{}")
    ap.add_argument("--source", default="replay,synth")
    ap.add_argument("--sessions", type=int, default=16)
    ap.add_argument("--rounds", type=int, default=1)
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--rows", default="0,1800")
    ap.add_argument("--opts", default="{}")
    ap.add_argument("--random", type=int, default=0)
    ap.add_argument("--objective", default="pnl")
    ap.add_argument("--out", default=None)
    ap.add_argument("--seed0", type=int, default=1)
    a = ap.parse_args()
    grid = json.loads(a.grid); fixed = json.loads(a.fixed); opts = json.loads(a.opts)
    keys = list(grid)
    pts = list(itertools.product(*[grid[k] for k in keys]))
    if a.random and a.random < len(pts):
        rng = np.random.default_rng(0)
        pts = [pts[i] for i in rng.choice(len(pts), a.random, replace=False)]
    specs = [a.bot + ":" + json.dumps({**fixed, **dict(zip(keys, p))}) for p in pts]
    labels = [f"g{i}" for i in range(len(specs))]
    t = time.time()
    summary, _ = evaluate(specs, a.source.split(","), a.sessions, a.intervals, a.rounds,
                          tuple(int(x) for x in a.rows.split(",")), a.seed0, None, opts, labels)
    rows = []
    for (lab, src), rs in summary.items():
        i = labels.index(lab)
        m = {k: float(np.mean([r.get(k, np.nan) for r in rs])) for k in rs[0]}
        m.update(dict(zip(keys, pts[i]))); m["source"] = src; m["label"] = lab
        rows.append(m)
    import pandas as pd
    D = pd.DataFrame(rows)
    D["sharpe"] = D.pnl / D.pnl_sd
    if "points" in D:
        pc = [c for c in D.columns if c.startswith("points@")]
        D["points_worst"] = D[pc].min(1) if pc else D.get("points")
    agg = D.groupby(keys)[[c for c in ["pnl", "pnl_sd", "sharpe", "fees", "ex_units", "cust", "notl", "edge", "points",
                                       "points_worst", "pen", "max_call"] if c in D]].mean()
    if "points_worst" in D:
        agg["points_worst"] = D.groupby(keys).points_worst.min()
    agg = agg.sort_values(a.objective, ascending=False)
    with __import__("pandas").option_context("display.width", 250, "display.max_columns", 30):
        print(agg.head(25).round(2))
    print(f"{len(specs)} points x {len(a.source.split(','))} sources x {a.sessions * a.rounds} sessions in {time.time() - t:.0f}s")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        D.to_csv(a.out, index=False)
        agg.to_csv(a.out.replace(".csv", "_agg.csv"))


if __name__ == "__main__":
    main()
