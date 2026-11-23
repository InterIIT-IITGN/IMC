"""Seat-rotating arena: every dealer (team bots + rival crowd) in ONE session, called and executed in a FIXED order (engine
order_mode="fixed": the first dealer is the fastest, as the first seat is in the live runner), with the order rotated
cyclically from session to session, so over n sessions each dealer sits in each position equally often (round robin).

    python round7/analysis/seat_arena.py --cands round7/results/v2_arena/arena.json --sessions 102 --intervals 400 --seed 160000 \
        --out round7/results/v2_arena_seats/synth.json
    python round7/analysis/seat_arena.py --report round7/results/v2_arena_seats/synth.json

Same sessions (generator fitted on the train half, same seeds, same customers and priors) as h2h_teammates.py --mode synth; the only
change is the call order. sessions should be a multiple of the number of dealers for a perfect round robin (17 dealers -> 102).
Every result carries its seat ("pos", 1 = first).
"""
import argparse
import json
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1"); os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "round7" / "analysis"))
from round6.sim import run as R  # noqa: E402
from round6.sim.arena_pair import CROWDS, CORES  # noqa: E402
from round6.sim.market6 import synth_session, ROSTER_R7  # noqa: E402
import holdout as HO  # noqa: E402
import h2h_teammates as H  # noqa: E402
from h2h_teammates import KEYS, load  # noqa: E402


def job(a):
    s, seed, n_int, crowd, cands = a
    K, Kt, Hh, train_roster = HO.setup()
    S = synth_session(Kt, n_int, seed, roster=train_roster, horizon=HO.HOR, rfq_max=K.rfq_max, event_informed=False)
    types = R.customer_types(ROSTER_R7)
    bots = []
    for n, v in cands.items():
        path, prm = (v[0], v[1]) if isinstance(v, list) else (v, {})
        bots.append((n, load(n, path, train_roster, prm)))
    bots += [(f"r{j}", R.load_dealer(CORES["r7"], {**prm, "roster": train_roster})) for j, prm in enumerate(CROWDS[crowd])]
    labels = [n for n, _ in bots]
    base = labels[:]
    random.Random(12345).shuffle(base)                       # one fixed base order, not "teammates first"
    k = s % len(base)
    order = base[k:] + base[:k]                              # round robin: the order rotates by one every session
    by = dict(bots)
    ordered = [(n, by[n]) for n in order]
    t0 = time.time()
    res = R.run_session(K, S, ordered, field=R.Field("war", types, seed, 4.0), seed=seed, quote_every="last",
                        horizon=HO.HOR, order_mode="fixed", version_on_trade=True)
    out = {}
    for n in res:
        out[n] = {x: float(res[n][x]) for x in KEYS}
        out[n]["pos"] = order.index(n) + 1
    return seed, out, time.time() - t0


def report(path):
    H.report(path, 400)                                       # the standard tables (means over all seats = seat balanced)
    out = json.load(open(path)); n = len(out)
    names = [b for b in out[0][1] if not (b[0] == "r" and b[1:].isdigit())]
    N = len(out[0][1])
    third = lambda p: 0 if p <= N / 3 else (1 if p <= 2 * N / 3 else 2)
    print(f"\n**Mean PnL by seat (seat 1 = first / fastest of {N} dealers; thirds of the order) and the same for fills**\n")
    print("| bot | front third | middle third | back third | seat 1 | seat 2 | seat 3 | last seat | fills front / middle / back |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for b in names:
        rows = [(o[1][b]["pos"], o[1][b]["pnl"], o[1][b]["n_fill"]) for o in out]
        t = [[r for r in rows if third(r[0]) == i] for i in range(3)]
        at = lambda p: np.mean([r[1] for r in rows if r[0] == p]) / 1e3 if any(r[0] == p for r in rows) else float("nan")
        print(f"| {b} | {np.mean([r[1] for r in t[0]]) / 1e3:+.1f}k | {np.mean([r[1] for r in t[1]]) / 1e3:+.1f}k | "
              f"{np.mean([r[1] for r in t[2]]) / 1e3:+.1f}k | {at(1):+.1f}k | {at(2):+.1f}k | {at(3):+.1f}k | {at(N):+.1f}k | "
              + " / ".join(f"{np.mean([r[2] for r in t[i]]):,.0f}" for i in range(3)) + " |")
    pos_all = {p: np.mean([o[1][b]["pnl"] for o in out for b in o[1] if o[1][b]["pos"] == p]) / 1e3 for p in range(1, N + 1)}
    print("\nMean PnL of all dealers by seat: " + ", ".join(f"{p}: {v:+.1f}k" for p, v in pos_all.items()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cands"); ap.add_argument("--sessions", type=int, default=102); ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--crowd", default="mixed6"); ap.add_argument("--seed", type=int, default=160000)
    ap.add_argument("--workers", type=int, default=11); ap.add_argument("--out"); ap.add_argument("--report")
    a = ap.parse_args()
    if a.report:
        report(a.report); sys.exit()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    cands = json.load(open(a.cands))
    jobs = [(s, a.seed + s, a.intervals, a.crowd, cands) for s in range(a.sessions)]
    out = []; t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(job, jobs)):
            out.append(r)
            print(f"session {i + 1}/{a.sessions} ({r[2]:.0f}s, elapsed {time.time() - t0:.0f}s)", flush=True)
            if (i + 1) % 10 == 0 or i + 1 == a.sessions:
                json.dump(out, open(a.out, "w"))
    report(a.out)
