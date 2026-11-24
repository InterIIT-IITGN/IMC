"""Screen the R8 candidate pool in the fast engine (the same jobs and seeds as tune8.py stage 2) and rank it.

    python round8/analysis/screen8.py run    --workers 11 --seeds 16 --out round8/results/screen
    python round8/analysis/screen8.py report --out round8/results/screen

Pool (23 candidates, the final field) = every bot's default and tune8 "tuned" (already run by tune8 combine / holdout: copied, not re-run) plus the
research variants (round8/PROSPERITY_IDEAS.md):
  trunc          settle_trunc=True: count only the part of each customer's 6-interval horizon before settlement
  tuned+trunc    the tuned params + settle_trunc
  trunc+flow0.7  settle_trunc + the flow budget x0.7 (the one change that gained PnL with t ~ +3 for every bot)
Every candidate plays alone against bhavay_r8 + harsh_r8 (defaults) and the mixed6 crowd (tune8.run_jobs).
Synthetic: seeds 901000.. (tune8 combine, 400 intervals); holdout: real R8 intervals 151-289, seeds 905000.. (139 int).
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "round8" / "analysis"))
import numpy as np  # noqa: E402
import tune8 as T  # noqa: E402

FAMILY = ("bhavay", "harsh", "akshit", "sayeed")
EXTRA = {"kalp7": "round8/strategies/kalp_r8_r7set.py"}


def pool():
    tuned = json.loads((ROOT / "round8/results/tune/tuned_params.json").read_text())
    c = {}
    for b, path in T.BOTS.items():
        c[(b, "default")] = [path, {}]
        if b in tuned:
            c[(b, "tuned")] = [path, tuned[b]]
    for b in FAMILY:
        path = T.BOTS[b]
        d = T.defaults(path)
        flow = T.grid(b, d)["flow budget x0.7"]
        tp = tuned.get(b, {})
        c[(b, "trunc")] = [path, {"settle_trunc": True}]
        c[(b, "tuned+trunc")] = [path, {**tp, "settle_trunc": True}]
        c[(b, "trunc+flow0.7")] = [path, {"settle_trunc": True, **flow}]
    for b, path in EXTRA.items():
        c[(b, "default")] = [path, {}]
    return c


def rank(out):
    syn = T.table(json.load(open(out / "synth.json")))
    hol = T.table(json.load(open(out / "holdout.json")))
    anc = T.ANCHOR
    rows = []
    for key in sorted(set(syn) & set(hol)):
        base = (key[0], "default")
        r = {"cand": f"{key[0]}|{key[1]}"}
        for tag, tb in (("syn", syn), ("hol", hol)):
            if base not in tb or anc not in tb:
                continue
            s = T.score(tb, key, base, anc)
            # vs the anchor (bhavay default) on the same seeds: comparable across bots
            seeds = sorted(set(tb[key]) & set(tb[anc]))
            d = np.array([tb[key][x]["pnl"] - tb[anc][x]["pnl"] for x in seeds])
            r.update({f"{tag}_pnl": s["pnl"], f"{tag}_d_own": s["dpnl"], f"{tag}_t_own": s["t"], f"{tag}_proxy": s["proxy"],
                      f"{tag}_d_anchor": d.mean(), f"{tag}_t_anchor": d.mean() / (d.std(ddof=1) / np.sqrt(len(d)) or 1),
                      f"{tag}_xf": s["xf"], f"{tag}_n": s["n"]})
        if "syn_proxy" in r and "hol_proxy" in r:
            r["score"] = 0.5 * (r["syn_proxy"] + r["hol_proxy"])
            rows.append(r)
    rows.sort(key=lambda r: -r["score"])
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=("run", "report"))
    ap.add_argument("--out", default="round8/results/screen")
    ap.add_argument("--workers", type=int, default=11)
    ap.add_argument("--seeds", type=int, default=16)
    a = ap.parse_args()
    out = ROOT / a.out; out.mkdir(parents=True, exist_ok=True)
    if a.stage == "run":
        for src, dst in (("combine.json", "synth.json"), ("holdout.json", "holdout.json")):
            if not (out / dst).is_file():
                shutil.copy(ROOT / "round8/results/tune" / src, out / dst)
        c = pool()
        (out / "pool.json").write_text(json.dumps({f"{b}|{l}": v for (b, l), v in c.items()}, indent=1))
        T.run_jobs(c, [900000 + 1000 + i for i in range(a.seeds)], out / "synth.json", a.workers, n_int=400)
        T.run_jobs(c, [900000 + 5000 + i for i in range(a.seeds)], out / "holdout.json", a.workers, mode="holdout", n_int=139)
    rows = rank(out)
    print("| # | candidate | score | synth proxy | holdout proxy | synth PnL | vs own default (t) | holdout PnL | vs own default (t) | vs bhavay default, holdout (t) | x fills (syn) |")
    print("|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for i, r in enumerate(rows, 1):
        print(f"| {i} | {r['cand']} | {r['score']:,.0f} | {r['syn_proxy']:,.0f} | {r['hol_proxy']:,.0f} | {r['syn_pnl']:,.0f} | "
              f"{r['syn_d_own']:+,.0f} ({r['syn_t_own']:+.1f}) | {r['hol_pnl']:,.0f} | {r['hol_d_own']:+,.0f} ({r['hol_t_own']:+.1f}) | "
              f"{r['hol_d_anchor']:+,.0f} ({r['hol_t_anchor']:+.1f}) | {r['syn_xf']:.2f} |")
    json.dump(rows, open(out / "ranking.json", "w"), indent=1)


if __name__ == "__main__":
    main()
