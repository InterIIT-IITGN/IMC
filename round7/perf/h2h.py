"""Head to head in ONE shared session: our candidates plus a rival crowd compete for the same RFQs and share the impact book.
    python -m round7.perf.h2h --sessions 100 --intervals 400 --out out/perf/h2h.json
Field: `war` x4 (calibrated to live R6), R7 roster/horizon, RFQs uniform 0-280, dealers called in random order each row.
"""
import argparse, json, os, sys, time
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1"); os.environ.setdefault("OMP_NUM_THREADS", "1")
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round6.sim import run as R
from round6.sim.arena_pair import CROWDS, CORES

CANDS = {"final_new": "round7/final_submission/3089_round7.py",
         "final_pre_speed": "round7/final_submission/candidates/3089_round7_prev_pre_speed.py",
         "prev_lf008": "round7/final_submission/candidates/3089_round7_prev_lf008.py",
         # higher-flow variants of the final: a bigger flow-loss budget and boost cap (E46: F2 = 0.6 / 40)
         "flow_F2": ["round7/final_submission/3089_round7.py", {"loss_frac": 0.6, "boost_max": 40.0}],
         "flow_F3": ["round7/final_submission/3089_round7.py", {"loss_frac": 1.0, "boost_max": 80.0}]}

def job(a):
    seed, n_int, crowd = a
    opts = {"source": "synth", "intervals": n_int, "round": "r7"}
    K, H, roster, horizon, _ = R.round_cfg(opts)
    S = R.make_session(opts, seed)
    types = R.customer_types(roster)
    bots = [(n, R.load_dealer(*(v if isinstance(v, list) else [v, {}]))) for n, v in CANDS.items()]
    bots += [(f"r{j}", R.load_dealer(CORES["r7"], prm)) for j, prm in enumerate(CROWDS[crowd])]
    field = R.Field("war", types, seed, 4.0)
    t0 = time.time()
    res = R.run_session(K, S, bots, field=field, seed=seed, quote_every="last", horizon=horizon, order_mode="random")
    keys = ("pnl", "n_fill", "notional", "edge_fair", "fees", "impact_cost", "breaches", "halted", "n_errors", "pen_int", "pen_end", "pen_mr")
    return seed, {k: {x: res[k][x] for x in keys} for k in res}, time.time() - t0

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", type=int, default=100); ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--crowd", default="mixed6"); ap.add_argument("--seed", type=int, default=31000)
    ap.add_argument("--workers", type=int, default=11); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    jobs = [(a.seed + s, a.intervals, a.crowd) for s in range(a.sessions)]
    out = []
    with ProcessPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(job, jobs)):
            out.append(r); print(f"session {i+1}/{a.sessions} done ({r[2]:.0f}s)", flush=True)
            json.dump(out, open(a.out, "w"))
