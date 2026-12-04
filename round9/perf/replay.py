"""Replay a recorded callback stream through bot files with the clock pinned to each call's recorded entry time.

    python round9/perf/replay.py REC.pkl BOT.py [BOT2.py]      # times callbacks; with two bots, requires identical outputs
    python round9/perf/replay.py REC.pkl BOT.py --profile       # cProfile of the replay
"""
import importlib.util
import math
import pickle
import sys
import time as _time

import numpy as np


class Clock:
    t = 0.0

    def time(self):
        return Clock.t


def load(path, tag):
    spec = importlib.util.spec_from_file_location(tag, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.time = Clock()                     # the bot's module-level `import time`
    return m


def read(path):
    recs = []
    with open(path, "rb") as f:
        while True:
            try:
                recs.append(pickle.load(f))
            except EOFError:
                break
    return recs


def same(a, b):
    if isinstance(a, float) or isinstance(b, float):
        return (isinstance(a, (int, float)) and isinstance(b, (int, float)) and
                (a == b or (math.isnan(a) and math.isnan(b))))
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return isinstance(b, (list, tuple)) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def run(path, recs, label):
    m = load(path, label)
    init = recs[0]
    Clock.t = init[2]
    d = m.Dealer(**init[1])
    outs, ts = [], {}
    for name, args, t, _ in recs[1:]:
        a = pickle.loads(args)
        Clock.t = t
        f = getattr(d, name)
        t0 = _time.perf_counter()
        out = f(*a) if name != "on_market" else f(a[0], a[1], None)
        ts.setdefault(name, []).append(_time.perf_counter() - t0)
        outs.append(out)
    return d, outs, ts


def main():
    recs = read(sys.argv[1])
    print(f"{len(recs) - 1} callbacks recorded")
    if "--profile" in sys.argv:
        import cProfile, pstats
        pr = cProfile.Profile(); pr.enable(); run(sys.argv[2], recs, "a"); pr.disable()
        pstats.Stats(pr).sort_stats("tottime").print_stats(30)
        return
    bots = [p for p in sys.argv[2:] if p.endswith(".py")]
    res = [run(p, recs, f"b{i}") for i, p in enumerate(bots)]
    for p, (d, outs, ts) in zip(bots, res):
        print(f"== {p}  errors {d.errors}")
        for name, v in ts.items():
            v = np.array(v) * 1e3
            print(f"  {name:20s} n {len(v):6d}  mean {v.mean():7.3f} ms  p50 {np.median(v):7.3f}  p95 {np.percentile(v, 95):7.3f}  p99 {np.percentile(v, 99):7.3f}  max {v.max():7.3f}")
    if len(res) == 2:
        bad = [i for i, (x, y) in enumerate(zip(res[0][1], res[1][1])) if not same(x, y)]
        rec_same = sum(same(pickle.loads(r[3]), o) for r, o in zip(recs[1:], res[0][1]))
        print(f"outputs identical: {len(bad) == 0} ({len(bad)} differ of {len(res[0][1])}); first differing calls {bad[:5]}")
        print(f"bot 1 reproduces the live outputs in {rec_same} of {len(recs) - 1} calls (the clock is pinned to the call's entry)")


if __name__ == "__main__":
    main()
