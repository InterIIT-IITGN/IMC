"""Compare two bot files call by call on a recording (round8/perf_record8.py, round7/perf/liveshape.py), with the order of
trades inside one action ignored (the same trades in another order), and optional random perturbations
(round7/perf/difftest.perturb). Reports mismatches by method.

    python -m round8.difftest8 out/perf8/rec_u.pkl BOT_A BOT_B [--perturb --seed 5]
"""
import argparse, copy, os, pickle, random, sys
from collections import Counter
from pathlib import Path
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from round7.perf.replay import effects, load, norm, same  # noqa: E402


def _sort_deep(x):
    """Sort every list/tuple of trade-like items (tuples or dicts) so that the same trades in another order compare equal."""
    if isinstance(x, dict):
        return tuple(sorted((k, _sort_deep(v)) for k, v in x.items()))
    if isinstance(x, (list, tuple)):
        items = [_sort_deep(v) for v in x]
        if items and all(isinstance(v, tuple) for v in items):
            return tuple(sorted(items, key=repr))
        return tuple(items)
    return x


def canon(method, out):
    o = norm(method, out)
    if method in ("on_market", "hedge"):
        return _sort_deep(o)
    return o


def close(a, b, rel=1e-12):
    """Equal up to `rel` relative difference in every float (1-ULP differences from np.exp vs math.exp)."""
    if isinstance(a, float) and isinstance(b, float):
        return a == b or abs(a - b) <= rel * max(abs(a), abs(b))
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(close(x, y, rel) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k], rel) for k in a)
    return a == b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rec"); ap.add_argument("a"); ap.add_argument("b")
    ap.add_argument("--perturb", action="store_true"); ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--rel", type=float, default=1e-12)
    a = ap.parse_args()
    rec = pickle.load(open(a.rec, "rb")); log = rec["log"]; params = rec.get("params") or {}
    rng = random.Random(a.seed)
    first_m = next(args[0] for m, args, _, _ in log if m == "on_market")
    ids = list(first_m["products"])
    lim = {p: s.get("interval_max_long", 100.0) for p, s in first_m["products"].items()}
    if a.perturb:
        from round7.perf.difftest import perturb
    dealers = []
    for tag, path in (("A", a.a), ("B", a.b)):
        mod, clock = load(path, tag)
        dealers.append((mod.Dealer(**params), clock))
    log2, outs = [], {"A": [], "B": []}
    tags = Counter()
    for m, args, t, _ in log:
        if a.perturb:
            args, tg = perturb(rng, m, args, ids, lim)
            for x in tg:
                tags[x] += 1
        for (d, clock), k in zip(dealers, ("A", "B")):
            clock.t = t
            outs[k].append(getattr(d, m)(*copy.deepcopy(args)))
        log2.append((m, args, t, None))
    eff = {k: effects(log2, [norm(m, o) for (m, _, _, _), o in zip(log2, v)]) for k, v in outs.items()}
    bad = Counter(); n = Counter(); order_or_ulp = Counter()
    for j, (m, _, _, _) in enumerate(log2):
        n[m] += 1
        if m in ("on_market", "hedge"):
            ca, cb = canon(m, outs["A"][j]), canon(m, outs["B"][j])
            ok = close(ca, cb, a.rel)
            if ok and norm(m, outs["A"][j]) != norm(m, outs["B"][j]):
                order_or_ulp[m] += 1
        else:
            ok = close(eff["A"][j], eff["B"][j], a.rel)
        if not ok:
            bad[m] += 1
            if bad[m] <= 2:
                print(f"  MISMATCH call {j} {m}: {str(canon(m, outs['A'][j]))[:250]} | {str(canon(m, outs['B'][j]))[:250]}")
    print(f"{a.rec} perturb={a.perturb} {dict(tags) if tags else ''}: calls {dict(n)}")
    print(f"  mismatches beyond trade order / {a.rel:g} relative: {dict(bad) or 0}; "
          f"differing only in trade order or last-digit floats: {dict(order_or_ulp) or 0}")
    print(f"  exceptions caught inside the bots (failed counters): A {getattr(dealers[0][0], 'failed', None)}, "
          f"B {getattr(dealers[1][0], 'failed', None)}")


if __name__ == "__main__":
    main()
