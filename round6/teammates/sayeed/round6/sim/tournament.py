"""20-dealer tournament: each candidate joins a field of 19 rival bots in the SAME shared sessions (paired seeds; the
crowd competes for every RFQ and shares the exchange impact), and is scored with the competition's points rule on the
20 dealers' per-session averages.

    python -m round6.sim.tournament --fields weak,mid,strong --sessions 8 --intervals 100 \
        --cands '{"bal_hf": ["round6/strategies/kalp_r6_balanced_hf.py", {}]}'

Fields (19 rivals, built from kalp_r6_core.py presets of round6/sim/arena_pair.py plus the organisers' starter; every rival
copy gets its own jittered settings so the field is not 19 clones):
    weak    8 starters, 5 flow dealers, 3 balanced-like, 3 leg racers
    mid     4 starters, 4 flow, 5 balanced-like, 4 racers, 2 volume-like
    strong  2 starters, 3 flow, 6 balanced-like, 5 racers (2 also trade formulas), 3 volume-like

Points per round (P = 2,500), N_t = 20 dealers, N_p = dealers with mean PnL > 0, rank i from 0:
    linear (PARTICIPANTS.md):  PnL (N_t - i)/N_t * P; volume and orders (N_p - i)/N_p * P/2 (only if PnL > 0)
    squared (team's earlier reading): the same fractions squared
"""
import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from round6.sim import run as R
from round6.sim.arena_pair import BAL, CORE, FLOW, RACER, RACER_F

STARTER = "r6/r6_participant.py"
VOLUME = {**BAL, "order_bonus": 15.0, "vol_bonus_bps": 10.0, "bonus_budget": 100.0}
JITTER = {"order_bonus": (0.5, 1.6), "vol_bonus_bps": (0.5, 1.6), "book_gamma": (0.7, 1.5), "cap_frac": (0.8, 1.0)}


def jitter(params, rng):
    out = dict(params)
    for k, (lo, hi) in JITTER.items():
        if k in out and isinstance(out[k], (int, float)) and out[k]:
            v = out[k] * rng.uniform(lo, hi)
            out[k] = min(v, 0.99) if k == "cap_frac" else v
    return out


def field(name, seed=7):
    rng = np.random.default_rng(seed)
    mix = {"weak": [("S", 8), ("F", 5), ("B", 3), ("R", 3)],
           "mid": [("S", 4), ("F", 4), ("B", 5), ("R", 4), ("V", 2)],
           "strong": [("S", 2), ("F", 3), ("B", 6), ("R", 3), ("RF", 2), ("V", 3)]}[name]
    preset = {"F": FLOW, "B": BAL, "R": RACER, "RF": RACER_F, "V": VOLUME}
    out = []
    for kind, n in mix:
        for _ in range(n):
            out.append((STARTER, {}) if kind == "S" else (CORE, jitter(preset[kind], rng)))
    assert len(out) == 19, len(out)
    return out


def job(args):
    cand, rivals, opts, seed = args
    _, out = R.job(([cand] + rivals, {**opts, "shared": True}, seed))
    return seed, {i: {k: out[i][k] for k in ("pnl", "notional", "n_fill", "breaches", "halted", "n_errors", "max_call")}
                  for i in out}


def frac(n, i):
    return (n - i) / n


def points(pnl, notional, fills, me=0, P=2500.0, squared=False):
    f = (lambda x: x * x) if squared else (lambda x: x)
    n_t = len(pnl)
    i_p = int(np.sum(pnl > pnl[me]))
    pts = f(frac(n_t, i_p)) * P
    if pnl[me] > 0:
        pos = pnl > 0
        n_p = int(pos.sum())
        i_v = int(np.sum(notional[pos] > notional[me])); i_o = int(np.sum(fills[pos] > fills[me]))
        pts += f(frac(n_p, i_v)) * P / 2 + f(frac(n_p, i_o)) * P / 2
        return pts, i_p + 1, i_v + 1, i_o + 1
    return pts, i_p + 1, None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cands", required=True, help='json {name: [path, params]}')
    ap.add_argument("--fields", default="weak,mid,strong")
    ap.add_argument("--sessions", type=int, default=8)
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--seed0", type=int, default=5000)
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--opts", default="{}", help="json sim options (as round6.sim.run --opts)")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    cands = {k: (v[0], v[1]) for k, v in json.loads(a.cands).items()}
    opts = {"source": "synth", "intervals": a.intervals, "field": "none", **json.loads(a.opts)}
    seeds = [a.seed0 + s for s in range(a.sessions)]
    dump = {}
    with ProcessPoolExecutor(max_workers=a.workers or max(1, (os.cpu_count() or 2) - 2)) as ex:
        for fname in a.fields.split(","):
            rivals = field(fname)
            print(f"\n=== field {fname}: 19 rivals, {a.sessions} sessions x {a.intervals} intervals, opts {json.loads(a.opts)}")
            print(f"{'candidate':<28}{'pnl':>9}{'se':>7}{'fills':>8}{'notional':>12}{'rkP':>5}{'rkV':>5}{'rkO':>5}"
                  f"{'pts lin':>9}{'pts sq':>8}{'brch':>6}{'err':>5}{'maxms':>7}  best rival pnl / fills / notional")
            t0 = time.time()
            futs = {cname: [ex.submit(job, (cand, rivals, opts, s)) for s in seeds] for cname, cand in cands.items()}
            for cname, cand in cands.items():
                res = [f.result() for f in futs[cname]]
                m = lambda k: np.array([np.mean([r[i][k] for _, r in res]) for i in range(20)])
                pnl, notl, fills = m("pnl"), m("notional"), m("n_fill")
                se = np.std([r[0]["pnl"] for _, r in res], ddof=1) / np.sqrt(len(res)) if len(res) > 1 else 0.0
                lin, rp, rv, ro = points(pnl, notl, fills)
                sq, *_ = points(pnl, notl, fills, squared=True)
                rv_s = "-" if rv is None else str(rv); ro_s = "-" if ro is None else str(ro)
                c0 = [r[0] for _, r in res]
                print(f"{cname:<28}{pnl[0]:>9,.0f}{se:>7,.0f}{fills[0]:>8,.0f}{notl[0]:>12,.0f}{rp:>5}{rv_s:>5}{ro_s:>5}"
                      f"{lin:>9,.0f}{sq:>8,.0f}{np.mean([c['breaches'] for c in c0]):>6.1f}{sum(c['n_errors'] for c in c0):>5}"
                      f"{max(c['max_call'] for c in c0) * 1000:>7.0f}  {pnl[1:].max():,.0f} / {fills[1:].max():,.0f} / "
                      f"{notl[1:].max():,.0f}   ({time.time() - t0:.0f}s)", flush=True)
                dump.setdefault(fname, {})[cname] = {"pnl": pnl.tolist(), "notional": notl.tolist(), "fills": fills.tolist(),
                                                     "points_lin": lin, "points_sq": sq, "ranks": [rp, rv, ro],
                                                     "cand_pnls": [c["pnl"] for c in c0]}
    if a.out:
        json.dump(dump, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
