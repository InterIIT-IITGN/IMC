"""Differential test of two bot files on a recording (record.py) with random input perturbations applied identically to
both: every on_market() / hedge() output must be equal, and quote() must leave the same quotes live (replay.effects).

    python -m round7.perf.difftest out/perf_khf/rec_max.pkl round7/strategies/kalp_harsh_r7.py round7/strategies/kalp_harsh_r7_fast.py

Perturbations (rates per call): quote orders thinned (a changed RFQ set within an interval), quote with P(accept) = 0
(nothing worth quoting), a product pushed beyond its interval limit (safety trim), a portfolio without pnl, positions
in another order or missing products, prices in another order.
"""
import argparse
import copy
import os
import pickle
import random
import sys
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from round7.perf.replay import effects, load, norm  # noqa: E402


def perturb(rng, method, args, ids, lim):
    args = copy.deepcopy(args)
    tag = []
    if method == "quote":
        orders, market, portfolio = args
        if orders and rng.random() < 0.08:
            orders = [o for o in orders if rng.random() > 0.15]; tag.append("thin")
        args = (orders, market, portfolio)
    if method in ("quote", "hedge", "on_market"):
        market = args[1] if method == "quote" else args[0]
        portfolio = args[2] if method == "quote" else args[1]
        if rng.random() < 0.03 and ids:
            p = rng.choice(ids); portfolio["positions"][p] = float(lim.get(p, 100.0)) * 2.5; tag.append("over")
        if rng.random() < 0.03:
            portfolio.pop("pnl", None); tag.append("nopnl")
        if rng.random() < 0.03:
            items = list(portfolio["positions"].items()); rng.shuffle(items)
            portfolio["positions"] = dict(items[: len(items) - (1 if rng.random() < 0.5 else 0)]); tag.append("pos")
        if rng.random() < 0.03:
            items = list(market["prices"].items()); rng.shuffle(items); market["prices"] = dict(items); tag.append("px")
    return args, tag


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("rec"); ap.add_argument("a"); ap.add_argument("b")
    ap.add_argument("--seed", type=int, default=5)
    a = ap.parse_args(argv)
    rng = random.Random(a.seed)
    rec = pickle.load(open(a.rec, "rb"))
    log = rec["log"]
    params = rec.get("params") or {}
    if isinstance(params, str):
        import json
        params = json.loads(params)
    ma, ca = load(a.a, "dA"); mb, cb = load(a.b, "dB")
    da, db = ma.Dealer(**params), mb.Dealer(**params)
    first_m = next(args[0] for m, args, _, _ in log if m == "on_market")
    ids = list(first_m["products"])
    lim = {p: s.get("interval_max_long", 100.0) for p, s in first_m["products"].items()}
    log2, outa, outb, tags = [], [], [], {}
    for method, args, t, _ in log:
        args, tag = perturb(rng, method, args, ids, lim)
        zero_acc = method == "quote" and rng.random() < 0.03
        res = []
        for d, clock in ((da, ca), (db, cb)):
            clock.t = t
            keep = None
            if zero_acc and getattr(d, "ready", False):
                keep = d.p_accept; d.p_accept = np.zeros_like(keep)
            res.append(norm(method, getattr(d, method)(*copy.deepcopy(args))))
            if keep is not None:
                d.p_accept = keep
        if zero_acc:
            tag.append("zeroacc")
        for x in tag:
            tags[x] = tags.get(x, 0) + 1
        log2.append((method, args, t, None)); outa.append(res[0]); outb.append(res[1])
    ea, eb = effects(log2, outa), effects(log2, outb)
    bad = [j for j in range(len(log2)) if ea[j] != eb[j]]
    print(f"{a.rec}: {len(log2)} calls, perturbations {tags}; mismatches: {len(bad)}")
    for j in bad[:5]:
        print("   ", j, log2[j][0], str(ea[j])[:200], "|", str(eb[j])[:200])
    print("failed counters:", getattr(da, "failed", None), getattr(db, "failed", None))


if __name__ == "__main__":
    main()
