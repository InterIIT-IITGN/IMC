"""E17: pick the promising live-session ideas from the fast-simulator results and write the real-time field.

    docker run --rm -v $PWD:/work -w /work imc-r8-sim python round8/analysis/live_select.py \
        --plan round8/analysis/live_plan.json --fast round8/results/live/fast.json --field round8/fields/bt_e17.json \
        > round8/results/live/e17_selection.md

Rule (fixed before the results, round8/LIVE_IDEAS_RESULTS.md): promising = paired PnL t >= 1 on synth and t >= -1 on the
holdout, or a points-proxy gain of >= 25 on both scenarios with no PnL loss (t >= -0.5 on both). At most 6 ideas, ranked by
t(synth) + t(holdout); when one bot has two or more promising ideas with disjoint options, their union is added as a combo
(B_LC / R_LC) while slots remain. Bases: best_r8, best_r8_qa3, harsh_v1, raj_v3; <= 10 candidates; crowd + impact fillers to 23.
If nothing qualifies, the two best ideas by t(synth) + t(holdout) go in as exploratory controls."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "round8" / "analysis"))
import arena8 as A  # noqa: E402
from round6.sim.arena_pair import CROWDS  # noqa: E402

BASE_PTS = None


def stats(tb, name, base):
    seeds = sorted(set(tb.get(name, {})) & set(tb.get(base, {})))
    if len(seeds) < 3:
        return None
    x = np.array([tb[name][s]["pnl"] for s in seeds]); y = np.array([tb[base][s]["pnl"] for s in seeds])
    d = x - y; se = d.std(ddof=1) / np.sqrt(len(d))
    rf = sum(tb[name][s]["n_fill"] for s in seeds) / max(1e-9, sum(tb[base][s]["n_fill"] for s in seeds))
    rn = sum(tb[name][s]["notional"] for s in seeds) / max(1e-9, sum(tb[base][s]["notional"] for s in seeds))
    rp = x.mean() / y.mean() if y.mean() > 0 else float("nan")
    pts = A.r7_points((rp, rf, rn))[0] if rp == rp and rp > 0 else 0.0
    return dict(n=len(seeds), d=d.mean(), se=se, t=d.mean() / se if se else 0.0, rf=rf, rn=rn, pts=pts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="round8/analysis/live_plan.json")
    ap.add_argument("--fast", default="round8/results/live/fast.json")
    ap.add_argument("--field", default="round8/fields/bt_e17.json")
    a = ap.parse_args()
    P = json.loads(Path(a.plan).read_text()); done = json.load(open(a.fast))
    by = {}
    for scen, seed, name, res, dt in done:
        by.setdefault(scen, {}).setdefault(name, {})[seed] = res
    base_pts = A.r7_points((1.0, 1.0, 1.0))[0]
    rows = []
    print(f"# E17 selection from {a.fast} ({len(done)} sessions)\n")
    print(f"Points proxy of the default = {base_pts:,.0f} (our R7 row).\n")
    print("| idea | base | synth diff (t) | holdout diff (t) | x fills syn / hold | x notional syn / hold | proxy syn / hold | promising |")
    print("|---|---|---|---|---|---|---|---|")
    for name, (path, prm, base) in P["variants"].items():
        if name == base:
            continue
        s = stats(by.get("synth", {}), name, base); h = stats(by.get("holdout", {}), name, base)
        if s is None or h is None:
            continue
        good = (s["t"] >= 1 and h["t"] >= -1) or (s["pts"] >= base_pts + 25 and h["pts"] >= base_pts + 25
                                                   and s["t"] >= -0.5 and h["t"] >= -0.5)
        rows.append((name, path, prm, base, s, h, good))
        print(f"| {name} | {base} | {s['d']:+,.0f} ({s['t']:+.1f}) | {h['d']:+,.0f} ({h['t']:+.1f}) | {s['rf']:.3f} / {h['rf']:.3f} | "
              f"{s['rn']:.3f} / {h['rn']:.3f} | {s['pts']:,.0f} / {h['pts']:,.0f} | {'YES' if good else ''} |")
    rows.sort(key=lambda r: -(r[4]["t"] + r[5]["t"]))
    pick = [r for r in rows if r[6]][:6]
    note = "promising"
    if not pick:
        pick = rows[:2]; note = "exploratory (nothing met the rule)"
    field = [{"name": "best_r8", "file": "round8/strategies/best_r8_live.py", "params": {}},
             {"name": "best_r8_qa3", "file": "round8/strategies/best_r8_live.py", "params": {"q_alpha": 3.0}},
             {"name": "harsh_v1", "file": "round8/strategies/harsh_r8_v1.py", "params": {}},
             {"name": "raj_v3", "file": "round8/strategies/raj_r8_v3_live.py", "params": {}}]
    for r in pick:
        field.append({"name": r[0], "file": r[1], "params": r[2]})
    for fam, path in (("B", "round8/strategies/best_r8_live.py"), ("R", "round8/strategies/raj_r8_v3_live.py")):
        mine = [r for r in pick if r[3] == fam and r[6]]
        union = {}
        okc = len(mine) >= 2
        for r in mine:
            if set(r[2]) & set(union):
                okc = False
            union.update(r[2])
        if okc and len(field) < 10:
            field.append({"name": f"{fam}_LC", "file": path, "params": union})
    for j, prm in enumerate(CROWDS["mixed6"]):
        field.append({"name": f"crowd{j}", "file": "round8/strategies/kalp_r8_core.py", "params": prm})
    k = 0
    while len(field) < 23:
        k += 1
        field.append({"name": f"impact{k:02d}", "file": "examples/impact_dealer.py", "params": {}})
    assert len(field) == 23
    Path(a.field).write_text(json.dumps(field, indent=1))
    print(f"\nE17 field ({note}): " + ", ".join(f"{f['name']} {json.dumps(f['params'])}" for f in field[:10]
                                           if not f["name"].startswith(("crowd", "impact"))))
    print(f"\nwritten {a.field}: {sum(1 for f in field if not f['name'].startswith(('crowd', 'impact')))} candidates + 6 crowd + {k} impact")


if __name__ == "__main__":
    main()
