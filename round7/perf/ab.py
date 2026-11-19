"""Interleaved A/B timing of two bot files on one recording (record.py): call j goes to bot A, then to bot B, so both
see the same machine load (useful on a busy machine, where separate replays drift). Outputs are not compared here
(replay.py does that); every bot gets the same inputs in the same order.

    python -m round7.perf.ab out/perf_khf/rec_max.pkl BOT_A BOT_B [--reps 3]

Reports, per callback, the median and mean over calls of the per-call minimum across repetitions, for A and B, and
the ratio B / A. The first on_market (setup) is reported separately.
"""
import argparse
import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import pickle  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from round7.perf.replay import load  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("rec")
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--reps", type=int, default=3)
    a = ap.parse_args(argv)
    with open(a.rec, "rb") as f:
        rec = pickle.load(f)
    log = rec["log"]
    params = rec.get("params") or {}
    if isinstance(params, str):
        import json
        params = json.loads(params)
    nlog = len(log)
    best = {"A": np.full(nlog, np.inf), "B": np.full(nlog, np.inf)}
    pc = time.perf_counter
    for r in range(a.reps):
        bots = {}
        for tag, path in (("A", a.a), ("B", a.b)):
            mod, clock = load(path, f"ab_{tag}_{r}")
            bots[tag] = (mod.Dealer(**params), clock)
        order = ("A", "B") if r % 2 == 0 else ("B", "A")
        for j, (method, args, t, _) in enumerate(log):
            for tag in order:
                d, clock = bots[tag]
                clock.t = t
                fn = getattr(d, method)
                s = pc(); fn(*args); dt = pc() - s
                if dt < best[tag][j]:
                    best[tag][j] = dt
    methods = [m for m, *_ in log]
    first_om = next(j for j, m in enumerate(methods) if m == "on_market")
    print(f"{a.rec}: {nlog} calls, {a.reps} interleaved repetitions (per-call minimum)")
    print(f"  A = {a.a}\n  B = {a.b}")
    print(f"  first on_market (setup): A {best['A'][first_om] * 1e3:.2f} ms, B {best['B'][first_om] * 1e3:.2f} ms")
    print(f"  {'method':20s} {'calls':>6s} {'A p50':>8s} {'B p50':>8s} {'A mean':>8s} {'B mean':>8s} {'A p99':>8s} {'B p99':>8s} {'B/A mean':>9s}")
    for m in ("on_market", "quote", "hedge", "on_customer_result", "on_ack"):
        js = [j for j, mm in enumerate(methods) if mm == m and j != first_om]
        if not js:
            continue
        va = best["A"][js] * 1e3; vb = best["B"][js] * 1e3
        print(f"  {m:20s} {len(js):6d} {np.median(va):8.3f} {np.median(vb):8.3f} {va.mean():8.3f} {vb.mean():8.3f} "
              f"{np.percentile(va, 99):8.3f} {np.percentile(vb, 99):8.3f} {vb.mean() / va.mean():9.3f}")
    tot_a = best["A"].sum(); tot_b = best["B"].sum()
    print(f"  total compute: A {tot_a:.3f} s, B {tot_b:.3f} s ({tot_b / tot_a:.3f})")


if __name__ == "__main__":
    main()
