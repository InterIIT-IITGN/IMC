"""Push a recorded call sequence (record.py) through the organisers' strategy worker (rfq.runner.Worker: a spawned
process, the pipe, the runner's output validation and JSON encoding) and time every round trip: what the live runner
waits for on each callback, our compute included. BLAS threads are left unpinned (numpy's default, as an unconfigured
live machine), unless --pin.

    python -m round7.perf.runner_bench out/perf/rec_max.pkl BOT [BOT2 ...] [--calls 8000] [--pin]

The worker runs on the real clock, so the bot's wall-clock rules (quote skip, in-flight staleness) may decide
differently from the recording: this measures time, replay.py checks outputs.
"""
import argparse
import os
import pickle
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def payload(method, args):
    if method == "quote":
        return {"orders": args[0], "market": args[1], "portfolio": args[2]}
    if method in ("hedge", "on_market"):
        return {"market": args[0], "portfolio": args[1]}
    if method == "on_customer_result":
        return {"result": args[0]}
    return {"ack": args[0]}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("rec")
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--calls", type=int, default=0, help="first N calls only (0 = all)")
    ap.add_argument("--pin", action="store_true", help="set the BLAS thread variables to 1 for the worker")
    a = ap.parse_args(argv)
    for v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        if a.pin:
            os.environ[v] = "1"
        else:
            os.environ.pop(v, None)
    from rfq.runner import Worker
    with open(a.rec, "rb") as f:
        log = pickle.load(f)["log"]
    if a.calls:
        log = log[:a.calls]
    import numpy as np
    for bot in a.bots:
        w = Worker(str(Path(bot).resolve()), {}, timeout=5.0)
        times = {}
        try:
            for method, args, _, _ in log:
                data = payload(method, args)
                s = time.perf_counter()
                w.call(method, data)
                times.setdefault(method, []).append(time.perf_counter() - s)
        finally:
            w.close()
        tot = sum(sum(v) for v in times.values())
        print(f"\n{bot}  (round trips through rfq.runner.Worker, BLAS {'pinned' if a.pin else 'unpinned'}; "
              f"{len(log)} calls, {tot:.1f} s)")
        print(f"  {'method':20s} {'calls':>6s} {'mean ms':>8s} {'p50':>7s} {'p90':>7s} {'p99':>7s} {'max':>7s} {'total s':>8s}")
        for m in ("on_market", "quote", "hedge", "on_customer_result", "on_ack"):
            if m in times:
                v = np.array(times[m]) * 1e3
                print(f"  {m:20s} {len(v):6d} {v.mean():8.3f} {np.percentile(v, 50):7.3f} {np.percentile(v, 90):7.3f} "
                      f"{np.percentile(v, 99):7.3f} {v.max():7.2f} {v.sum() / 1e3:8.3f}")


if __name__ == "__main__":
    main()
