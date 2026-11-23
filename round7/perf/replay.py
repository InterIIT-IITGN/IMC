"""Replay a recorded call sequence (record.py) into one or more bot files: per-callback timing and an exact comparison of
every output with the recording (the bot that was recorded) or with the first bot given.

    python -m round7.perf.replay out/perf/rec_u.pkl BOT [BOT2 ...] [--reps 3] [--profile on_market] [--mem]

on_market() and hedge() outputs must be identical; quote() outputs are compared as the quotes they leave live at the
exchange (a price sets ours, None removes it, each interval starts empty), so leaving out a no-op None is not a difference.
Timing runs single-threaded BLAS. Each bot is replayed `reps` times; the reported time per call is the minimum over the
repetitions (the least disturbed by the OS), the mismatch count is from the first.
"""
import argparse
import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import importlib.util  # noqa: E402
import math  # noqa: E402
import pickle  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from round7.perf.record import FakeTime  # noqa: E402


def load(path, tag):
    spec = importlib.util.spec_from_file_location(f"replay_{tag}", str(ROOT / path) if not os.path.isabs(path) else path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    clock = FakeTime()
    mod.time = clock
    return mod, clock


def norm(method, out):
    """Outputs in one comparable form (hedge may return tuples or dicts; quote a dict)."""
    if out is None:
        return None
    if method == "quote":
        return {k: (None if v is None else float(v)) for k, v in out.items()}
    if method == "hedge":
        res = []
        for tr in out:
            if isinstance(tr, dict):
                res.append((tr.get("product_id"), tr.get("side"), float(tr.get("quantity")),
                            None if tr.get("limit_price") is None else float(tr["limit_price"])))
            else:
                res.append((tr[0], tr[1], float(tr[2]), float(tr[3]) if len(tr) > 3 and tr[3] is not None else None))
        return res
    if method == "on_market":
        res = []
        for act in out:
            items = []
            for tr in act.get("trades") or []:
                items.append((tr.get("product_id"), tr.get("side"), float(tr.get("quantity")),
                              None if tr.get("limit_price") is None else float(tr["limit_price"])))
            res.append((act.get("type"), items))
        return res
    return out


def effects(log, outs):
    """quote() outputs as what the exchange holds afterwards (runner + set_quote semantics: a price sets our quote, None
    removes it, every new interval starts empty): two bots are equivalent if they leave the same quotes live after
    every call, whether or not they send None for RFQs they never quoted."""
    res = list(outs)
    live = {}; live_k = None
    for j, (method, args, _, _) in enumerate(log):
        if method != "quote" or outs[j] is None:
            continue
        k = args[1].get("interval_id")
        if k != live_k:
            live = {}; live_k = k
        for oid, px in outs[j].items():
            if px is None:
                live.pop(oid, None)
            else:
                live[oid] = px
        res[j] = tuple(sorted(live.items()))
    return res


def same(a, b, rel=0.0):
    if rel == 0.0:
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, float):
        return a == b or abs(a - b) <= rel * max(abs(a), abs(b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k], rel) for k in a)
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(same(x, y, rel) for x, y in zip(a, b))
    return a == b


def run(path, log, tag, params, profile=None, mem=False, ref=None, rel=0.0, max_show=5):
    """One replay: (per-method times in s, outputs, n mismatches vs ref, setup time, memory info)."""
    mod, clock = load(path, tag)
    t0 = time.perf_counter()
    dealer = mod.Dealer(**params)
    t_init = time.perf_counter() - t0
    times = {}
    outs = []
    bad = 0
    prof = None
    if profile:
        import cProfile
        prof = cProfile.Profile()
    if mem:
        import tracemalloc
        tracemalloc.start()
    pc = time.perf_counter
    for j, (method, args, t, _) in enumerate(log):
        clock.t = t
        fn = getattr(dealer, method)
        if prof is not None and method in profile:
            prof.enable()
            s = pc(); out = fn(*args); dt = pc() - s
            prof.disable()
        else:
            s = pc(); out = fn(*args); dt = pc() - s
        times.setdefault(method, []).append(dt)
        outs.append(norm(method, out))
    if ref is not None:
        eff = effects(log, outs)
        for j, o in enumerate(eff):
            if not same(o, ref[j], rel):
                bad += 1
                if bad <= max_show:
                    print(f"   MISMATCH {tag} call {j} {log[j][0]}: {str(o)[:300]} vs {str(ref[j])[:300]}")
    meminfo = None
    if mem:
        import tracemalloc
        cur, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        meminfo = (cur, peak)
    return times, outs, bad, t_init, meminfo, prof, dealer


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("rec")
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--profile", default=None, help="comma list of methods to cProfile (one extra replay)")
    ap.add_argument("--mem", action="store_true", help="tracemalloc peak (one extra replay)")
    ap.add_argument("--rel", type=float, default=0.0, help="relative float tolerance for the comparison (0 = exact)")
    ap.add_argument("--vs-first", action="store_true", help="compare with the first bot's outputs, not the recording")
    a = ap.parse_args(argv)
    with open(a.rec, "rb") as f:
        rec = pickle.load(f)
    log = rec["log"]
    params = rec.get("params") or {}
    recorded = effects(log, [norm(m, pickle.loads(o)) for m, _, _, o in log])
    print(f"{a.rec}: {len(log)} calls, recorded bot {rec['bot']} {rec.get('summary')}")
    ref = recorded
    rows = []
    for b_i, path in enumerate(a.bots):
        best = None
        bad0 = None
        for r in range(a.reps):
            times, outs, bad, t_init, _, _, _ = run(path, log, f"{b_i}_{r}", params, ref=ref if r == 0 else None, rel=a.rel)
            if r == 0:
                bad0 = bad
                if a.vs_first and b_i == 0:
                    ref = effects(log, outs)
            if best is None:
                best = {m: np.array(v) for m, v in times.items()}
                best_init = t_init
            else:
                for m, v in times.items():
                    best[m] = np.minimum(best[m], np.array(v))
                best_init = min(best_init, t_init)
        rows.append((path, best, bad0, best_init))
        if a.mem:
            _, _, _, _, meminfo, _, dealer = run(path, log, f"{b_i}_mem", params, mem=True)
            print(f"  {path}: tracemalloc current {meminfo[0] / 1e6:.2f} MB, peak {meminfo[1] / 1e6:.2f} MB")
        if a.profile:
            import pstats
            _, _, _, _, _, prof, _ = run(path, log, f"{b_i}_prof", params, profile=set(a.profile.split(",")))
            print(f"--- profile {path} ({a.profile})")
            pstats.Stats(prof).sort_stats("tottime").print_stats(25)
    methods = ["on_market", "quote", "hedge", "on_customer_result", "on_ack"]
    for path, best, bad, t_init in rows:
        print(f"\n{path}  (mismatches vs {'first bot' if a.vs_first else 'recording'}: {bad}; Dealer() {t_init * 1e3:.0f} ms)")
        print(f"  {'method':20s} {'calls':>6s} {'mean ms':>8s} {'p50':>7s} {'p90':>7s} {'p99':>7s} {'max':>7s} {'total s':>8s}")
        for m in methods:
            if m not in best:
                continue
            v = best[m] * 1e3
            print(f"  {m:20s} {len(v):6d} {v.mean():8.3f} {np.percentile(v, 50):7.3f} {np.percentile(v, 90):7.3f} "
                  f"{np.percentile(v, 99):7.3f} {v.max():7.2f} {v.sum() / 1e3:8.3f}")


if __name__ == "__main__":
    main()
