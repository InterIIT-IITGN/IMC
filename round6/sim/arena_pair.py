"""Paired crowded arenas: each candidate plays the SAME sessions (seeds) inside the same crowd of rival bots, one
candidate per arena, so differences come from the candidate alone (the crowd reacts to it, as it would live).

    python -m round6.sim.arena_pair --crowd racers6 --cands '{"bal": ["round6/strategies/kalp_r6_balanced.py", {}],
        "bal_fade": ["round6/strategies/kalp_r6_balanced.py", {"fade": true}]}' --sessions 24 --intervals 100 --order last

--order: random (trades arrive in random order each row), last (the candidate is always the slowest), first.
Crowds (rivals; all built from kalp_r6_core.py):
    racers6      6 alpha racers on the legs only, no limit price, aggressive size (book_gamma 0.75)
    racers6f     the same, also trading formula products
    mixed6       3 legs racers + 3 balanced-like bots (limit-priced, formula book)
    hedgers6     6 flow dealers that only trade the exchange for limits (little impact)
"""
import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from round6.sim import run as R

CORES = {"r6": "round6/strategies/kalp_r6_core.py", "r7": "round7/strategies/kalp_r7_core.py",
         "r8": "round8/strategies/kalp_r8_core.py"}
RACER = {"book_lambda": None, "book_gamma": 0.75, "book_formula": False, "book_vs_screen": False, "book_frac": 1.0,
         "cap_frac": 0.97, "order_bonus": 3.0}
RACER_F = {**RACER, "book_formula": True}
BAL = {"book_formula": True, "book_vs_screen": False, "cap_frac": 0.97, "book_frac": 1.0, "hedge_frac": 0.99,
       "book_gamma": 1.5, "order_bonus": 6.0, "vol_bonus_bps": 6.0, "bonus_budget": 50.0}
FLOW = {"book": False, "order_bonus": 3.0, "vol_bonus_bps": 5.0}
# rivals that run our R6/R7 final's settings and buy flow like F1 / F2 (round7 E47)
FINAL_LIKE = {**BAL, "fair_mode": "hybrid", "fade": True, "fade_k": 0.5, "share_target": 0.15, "loss_frac": 0.08,
              "bonus_budget": 5.0, "budget_band": 100.0, "profile_prior": 30.0, "bk_from": 40, "bk_w": 1.0, "bk_floor": 0.4}
F1R = {**FINAL_LIKE, "loss_frac": 0.35, "boost_max": 20.0}
F2R = {**FINAL_LIKE, "loss_frac": 0.6, "boost_max": 40.0}
CROWDS = {
    "flowbuy6": [RACER] * 3 + [F1R] * 3,      # 3 racers + 3 final-like bots buying flow as F1
    "flowbuy6x": [RACER] * 3 + [F2R] * 3,     # the same with F2-strength flow buying
    "flowclone6": [F1R] * 6,                  # six F1 clones

    "racers6": [RACER] * 6,
    "racers6f": [RACER_F] * 6,
    "racers3": [RACER] * 3,
    "mixed6": [RACER] * 3 + [BAL] * 3,
    "hedgers6": [FLOW] * 6,
}


def job(args):
    cname, cand, crowd, opts, seed = args
    K, H, roster, horizon, _ = R.round_cfg(opts)
    S = R.make_session(opts, seed)
    types = R.customer_types(roster)
    core = CORES[K.name]
    rivals = [(f"r{j}", R.load_dealer(core, prm)) for j, prm in enumerate(crowd)]
    me = ("me", R.load_dealer(cand[0], cand[1]))
    order = opts.get("order", "random")
    bots = rivals + [me] if order in ("random", "last") else [me] + rivals
    eng = dict(seed=seed, quote_every=opts.get("quote_every", "last"), cap=tuple(opts.get("cap", (0.003, 0.012))),
               cap_mult=opts.get("cap_mult", 1.0), hl_sigma=opts.get("hl_sigma", 0.4), damping=opts.get("damping", 0.01),
               horizon=horizon, version_on_trade=opts.get("version_on_trade", False),
               order_mode="random" if order == "random" else "fixed")
    field = R.Field(opts.get("field", "informed"), types, seed, opts.get("field_scale", 1.0))
    t0 = time.time()
    res = R.run_session(K, S, bots, field=field, **eng)
    m = res["me"]
    crowd_pnl = float(np.mean([res[f"r{j}"]["pnl"] for j in range(len(crowd))])) if crowd else 0.0
    return cname, seed, {k: m[k] for k in ("pnl", "n_fill", "notional", "edge_fair", "inventory_pnl", "fees", "impact_cost",
                                            "ex_units", "breaches", "halted", "n_errors", "pen_int", "pen_end", "pen_mr")} | \
        {"crowd_pnl": crowd_pnl, "secs": time.time() - t0}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--crowd", default="racers6")
    ap.add_argument("--cands", required=True, help='json {name: [path, params]}')
    ap.add_argument("--sessions", type=int, default=24)
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--seed", type=int, default=9000)
    ap.add_argument("--order", default="random")
    ap.add_argument("--field", default="informed")
    ap.add_argument("--round", default="r6")
    ap.add_argument("--opts", default="{}")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    cands = json.loads(a.cands)
    crowd = CROWDS[a.crowd]
    opts = {"source": "synth", "intervals": a.intervals, "field": a.field, "order": a.order, "round": a.round} | json.loads(a.opts)
    jobs = [(cn, cv, crowd, opts, a.seed + s) for s in range(a.sessions) for cn, cv in cands.items()]
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        out = list(ex.map(job, jobs))
    res = {cn: {} for cn in cands}
    for cn, seed, r in out:
        res[cn][seed] = r
    names = list(cands)
    seeds = sorted(res[names[0]])
    print(f"crowd {a.crowd} order {a.order} sessions {a.sessions} x {a.intervals} intervals opts {json.dumps(json.loads(a.opts))} "
          f"({time.time() - t0:.0f} s)")
    print(f"{'candidate':24s} {'pnl':>9s} {'se':>7s} {'diff':>8s} {'se':>7s} {'fills':>7s} {'notional':>10s} {'edge':>8s} "
          f"{'inv':>9s} {'fees':>7s} {'impact':>8s} {'ex_units':>8s} {'pen':>6s} {'brch':>5s} {'crowd':>8s}")
    base = np.array([res[names[0]][s]["pnl"] for s in seeds])
    rows = []
    for cn in names:
        rs = [res[cn][s] for s in seeds]
        pnl = np.array([r["pnl"] for r in rs]); d = pnl - base
        g = lambda k: float(np.mean([r[k] for r in rs]))
        n = len(rs)
        print(f"{cn[:24]:24s} {pnl.mean():9.0f} {pnl.std(ddof=1) / np.sqrt(n):7.0f} {d.mean():8.0f} {d.std(ddof=1) / np.sqrt(n):7.0f} "
              f"{g('n_fill'):7.0f} {g('notional'):10.0f} {g('edge_fair'):8.0f} {g('inventory_pnl'):9.0f} {g('fees'):7.0f} "
              f"{g('impact_cost'):8.0f} {g('ex_units'):8.0f} {g('pen_int') + g('pen_end') + g('pen_mr'):6.0f} {g('breaches'):5.1f} "
              f"{g('crowd_pnl'):8.0f}")
        rows.append({"cand": cn, "pnl": pnl.mean(), "se": pnl.std(ddof=1) / np.sqrt(n), "diff": d.mean(),
                     "diff_se": d.std(ddof=1) / np.sqrt(n), "fills": g("n_fill"), "notional": g("notional"),
                     "crowd": g("crowd_pnl"), "errors": sum(r["n_errors"] for r in rs), "pnls": pnl.tolist()})
        if any(r["n_errors"] for r in rs):
            print("   ERRORS", sum(r["n_errors"] for r in rs))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump({"crowd": a.crowd, "order": a.order, "opts": opts, "rows": rows}, f, indent=1)


if __name__ == "__main__":
    main()
