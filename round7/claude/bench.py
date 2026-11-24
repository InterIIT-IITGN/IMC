"""Paired benchmark of variants of one seat in Harsh's 23-team arena (round7/harsh/arena23.py).

Each variant replaces the `harsh` seat (label `me`) and plays the SAME sessions against the same 22 others. All
variant x seed jobs share one process pool. Output: per-variant PnL, flow, round points (PS rule), bootstrap points and
P(eligible), and the paired difference to the first variant.

    python -m round7.claude.bench --name e1 --variants '{"base": ["round7/harsh/harsh_r7_v1.py", {}], ...}' \\
        --field r6like --gen r7train --sessions 16 --intervals 400 --seed 61000
"""
import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from round7.harsh import arena23 as A

OUT = Path(__file__).resolve().parent / "results"


def run_one(args):
    name, spec, gen, n_int, seed, opts = args
    seed, out, dt = A.job((spec, gen, n_int, seed, opts))
    keep = ("pnl", "n_fill", "notional", "edge_fair", "inventory_pnl", "fees", "impact_cost", "breaches")
    slim = {lab: {k: v.get(k, 0.0) for k in keep} | {"pen": sum(v.get(k, 0.0) for k in ("pen_int", "pen_end", "pen_mr"))}
            for lab, v in out.items()}
    return name, seed, slim, dt


def my_points(sess, labels, idx):
    """Round points of `me` on the sessions idx (list of per-session dicts)."""
    n = len(idx)
    pnl = {l: sum(sess[i][l]["pnl"] for i in idx) / n for l in labels}
    notl = {l: sum(sess[i][l]["notional"] for i in idx) / n for l in labels}
    fills = {l: sum(sess[i][l]["n_fill"] for i in idx) / n for l in labels}
    return float(A.points(pnl, notl, fills)["me"][3])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--variants", required=True, help="json {name: [path, params]} or @file; the first is the reference")
    ap.add_argument("--field", default="r6like")
    ap.add_argument("--gen", default="r7train")
    ap.add_argument("--sessions", type=int, default=16)
    ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--seed", type=int, default=61000)
    ap.add_argument("--opts", default="{}")
    ap.add_argument("--drop", default="")
    ap.add_argument("--workers", type=int, default=20)
    a = ap.parse_args()
    variants = json.loads(Path(a.variants[1:]).read_text() if a.variants.startswith("@") else a.variants)
    opts = json.loads(a.opts)
    base = [list(x) for x in A.FIELDS[a.field] if x[0] != "harsh" and x[0] not in a.drop.split(",")]
    jobs = []
    for vn, (path, prm) in variants.items():
        spec = tuple(tuple(x) for x in (([["me", path, prm]] + base) if opts.get("seat") == "first" else (base + [["me", path, prm]])))  # with order_mode "fixed": seat first / last
        jobs += [(vn, spec, a.gen, a.intervals, a.seed + s, opts) for s in range(a.sessions)]
    jobs.sort(key=lambda j: j[4])
    labels = [x[0] for x in base] + ["me"]
    res = {vn: {} for vn in variants}
    t0 = time.time()
    OUT.mkdir(exist_ok=True)
    raw = OUT / f"{a.name}.json"
    with ProcessPoolExecutor(a.workers) as ex:
        for vn, seed, slim, dt in ex.map(run_one, jobs):
            res[vn][seed] = slim
    raw.write_text(json.dumps({"args": vars(a), "variants": variants, "labels": labels,
                               "res": {vn: {str(s): r for s, r in d.items()} for vn, d in res.items()}}))
    report(raw, time.time() - t0)


def report(raw, secs=0.0):
    d = json.loads(Path(raw).read_text())
    a, labels, res = d["args"], d["labels"], d["res"]
    seeds = sorted(next(iter(res.values())), key=int)
    n = len(seeds)
    rng = np.random.default_rng(7)
    boot = rng.integers(0, n, (400, n))
    ref = None
    lines = [f"{a['name']}: field={a['field']} gen={a['gen']} {n} x {a['intervals']} int, seeds {a['seed']}+, opts {a['opts']} "
             f"drop [{a['drop']}] ({secs:.0f} s)",
             f"{'variant':24s} {'pnl':>8s} {'se':>6s} {'worst':>7s} {'fills':>6s} {'notl M':>7s} {'impact':>7s} {'pen':>5s} | "
             f"{'points':>6s} {'boot':>5s} {'P(el)':>5s} | {'d pnl':>7s} {'(se)':>6s} {'d fills':>7s} {'d notl':>6s} {'d pts':>6s} "
             f"{'best rival pnl':>14s}"]
    for vn, r in res.items():
        sess = [r[s] for s in seeds]
        g = lambda k: np.array([x["me"][k] for x in sess])
        pnl, fills, notl = g("pnl"), g("n_fill"), g("notional")
        pts = my_points(sess, labels, range(n))
        bs = np.array([my_points(sess, labels, ix) for ix in boot])
        pel = float((pnl[boot].mean(1) > 0).mean())
        riv = np.array([[x[l]["pnl"] for l in labels[:-1]] for x in sess]).mean(0)
        if ref is None:
            ref = (pnl, fills, notl, pts)
            dtxt = f"{'ref':>7s} {'':>6s} {'':>7s} {'':>6s} {'':>6s}"
        else:
            dp = pnl - ref[0]
            dtxt = (f"{dp.mean():+7.0f} {dp.std(ddof=1) / np.sqrt(n):6.0f} {(fills - ref[1]).mean():+7.0f} "
                    f"{(notl - ref[2]).mean() / 1e6:+6.2f} {pts - ref[3]:+6.0f}")
        lines.append(f"{vn[:24]:24s} {pnl.mean():8.0f} {pnl.std(ddof=1) / np.sqrt(n):6.0f} {pnl.min():7.0f} {fills.mean():6.0f} "
                     f"{notl.mean() / 1e6:7.2f} {g('impact_cost').mean():7.0f} {g('pen').mean():5.0f} | {pts:6.0f} {bs.mean():5.0f} "
                     f"{pel:5.2f} | {dtxt} {labels[int(np.argmax(riv))][:8]:>8s} {riv.max():5.0f}")
    txt = "\n".join(lines)
    Path(str(raw).replace(".json", ".txt")).write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
