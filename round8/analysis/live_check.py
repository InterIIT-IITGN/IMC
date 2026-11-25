"""E17 check: best_r8_live / raj_r8_v3_live with default options reproduce their parents exactly on a paired fast-sim
session, and every L-option runs with 0 internal errors (prints the option counters lv_n).

    docker run --rm -v $PWD:/work -w /work -e OPENBLAS_NUM_THREADS=1 imc-r8-sim python round8/analysis/live_check.py [--intervals 30]
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "round8" / "analysis"))
from ideas_check import play  # noqa: E402

PAIRS = [("best_r8", "round8/strategies/best_r8.py", "round8/strategies/best_r8_live.py"),
         ("raj_v3", "round8/strategies/raj_r8_v3.py", "round8/strategies/raj_r8_v3_live.py")]
OPTS = [{"smart_off": True}, {"smart_add": 10.0}, {"l2_neg": 2.0}, {"l2_cut": 10.0}, {"l3": [-6.0, 0.0, 4.0]},
        {"l4_lots": 3}, {"l5_hold": 0.4, "l5_min_bps": 2.0}, {"l6_sec": 2.0}, {"l7_fade": 1.5, "l7_follow": 0.5},
        {"l4_lots": 3, "l5_hold": 0.4}]


def one(a):
    path, prm, seed, n = a
    rivals = json.loads((ROOT / "round8/fields/rivals_e13.json").read_text())
    r, failed, err, me = play(path, prm, seed, n, rivals)
    return r, failed, (err or "")[-400:], list(getattr(me, "lv_n", []))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--intervals", type=int, default=30)
    ap.add_argument("--seed", type=int, default=919000)
    a = ap.parse_args()
    jobs = []
    for lab, par, liv in PAIRS:
        jobs.append((lab, "parent", (par, {}, a.seed, a.intervals)))
        jobs.append((lab, "live-default", (liv, {}, a.seed, a.intervals)))
        for o in OPTS:
            jobs.append((lab, json.dumps(o), (liv, o, a.seed, a.intervals)))
    with ProcessPoolExecutor(12) as ex:
        res = list(ex.map(one, [j[2] for j in jobs]))
    ok = True
    base = {}
    for (lab, name, _), (r, failed, err, lvn) in zip(jobs, res):
        if name == "parent":
            base[lab] = r
        same = ""
        if name == "live-default":
            same = "IDENTICAL" if r == base[lab] else "DIFFERENT"
            ok &= r == base[lab]
        ok &= failed == 0
        print(f"{lab:8s} {name:40s} pnl {r['pnl']:>12,.0f} fills {r['n_fill']:>6.0f} failed {failed} lv_n {lvn} {same}")
        if failed:
            print("   ", err.replace("\n", "\n    "))
    print("ALL OK" if ok else "PROBLEM")


if __name__ == "__main__":
    main()
