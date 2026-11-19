"""Shared arena for the R7 team candidates: Kalp's final, Raj's candidate, Sayeed's bot, plus the mixed6 rival crowd, all in
ONE session per seed (same RFQs, same impact book, random call order), rival field `war` x4, R7 customer ids.

    python round7/analysis/h2h_teammates.py --mode synth   --sessions 300 --intervals 400 --out round7/results/h2h_team/synth.json
    python round7/analysis/h2h_teammates.py --mode holdout --sessions 300 --out round7/results/h2h_team/holdout.json
    python round7/analysis/h2h_teammates.py --report round7/results/h2h_team/synth.json   (holdout files: name contains 'holdout')

synth:   generator fitted on the TRAIN half only (intervals 1-150, synth_r7train.json); customers' true accuracies = train roster.
holdout: the real intervals 151-289 replayed (139 intervals). One price path: seeds change hidden limits, call order and engine
         randomness only, so the se measures engine noise, not path luck.
Every bot gets the TRAIN roster as its customer prior (Sayeed's embedded ROSTER is overwritten per instance), so nobody has seen
the holdout. version_on_trade on (as in the organisers' engine).
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1"); os.environ.setdefault("OMP_NUM_THREADS", "1")
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "round7" / "analysis"))
from round6.sim import run as R  # noqa: E402
from round6.sim.arena_pair import CROWDS, CORES  # noqa: E402
from round6.sim.market6 import synth_session, replay_session, ROSTER_R7  # noqa: E402
import holdout as HO  # noqa: E402

CANDS = {"kalp_final": "round7/final_submission/3089_round7.py",
         "raj_kA_end": "round7/raj/raj_r7_kA_end.py",
         "sayeed_r7": "round7/sayeed/sayeed_r7.py"}
KEYS = ("pnl", "n_fill", "notional", "edge_fair", "inventory_pnl", "fees", "impact_cost", "ex_units", "breaches", "halted",
        "n_errors", "pen_int", "pen_end", "pen_mr")


def load(name, path, roster, params=None):
    """Load a bot with the train roster as its customer prior: through its `roster` argument when it has one, else by
    overwriting its module-level ROSTER (Sayeed's bot and kalp_sayeed_r7; the module is fresh per load)."""
    import inspect
    params = dict(params or {})
    probe = R.load_dealer(path, params)
    if "roster" in inspect.signature(type(probe).__init__).parameters:
        return R.load_dealer(path, {**params, "roster": roster})
    g = type(probe).__init__.__globals__
    g["ROSTER"].clear(); g["ROSTER"].update(roster)
    return probe


def job(a):
    mode, seed, n_int, crowd, cands = a
    K, Kt, H, train_roster = HO.setup()
    if mode == "synth":
        S = synth_session(Kt, n_int, seed, roster=train_roster, horizon=HO.HOR, rfq_max=K.rfq_max, event_informed=False)
    else:
        S = replay_session(K, HO.window(H, HO.SPLIT), n_int=HO.SPLIT - 11, seed=seed)
    types = R.customer_types(ROSTER_R7)
    bots = []
    for n, v in cands.items():
        path, prm = (v[0], v[1]) if isinstance(v, list) else (v, {})
        bots.append((n, load(n, path, train_roster, prm)))
    bots += [(f"r{j}", R.load_dealer(CORES["r7"], {**prm, "roster": train_roster})) for j, prm in enumerate(CROWDS[crowd])]
    t0 = time.time()
    res = R.run_session(K, S, bots, field=R.Field("war", types, seed, 4.0), seed=seed, quote_every="last",
                        horizon=HO.HOR, order_mode="random", version_on_trade=True)
    return seed, {k: {x: float(res[k][x]) for x in KEYS} for k in res}, time.time() - t0


def report(path, n_int=400):
    out = json.load(open(path))
    names = list(out[0][1])
    n = len(out)
    M = {k: np.array([[o[1][b][k] for b in names] for o in out]) for k in KEYS}
    rank = (-M["pnl"]).argsort(1).argsort(1) + 1
    print(f"{path}: {n} sessions, {len(names)} dealers in each")
    print(f"| bot | mean PnL | se | P(loss) | fills | notional | edge vs fair | inventory | fees | impact | penalties | breaches | errors | mean PnL rank |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for i, b in enumerate(names):
        p = M["pnl"][:, i]
        pen = M["pen_int"][:, i] + M["pen_end"][:, i] + M["pen_mr"][:, i]
        print(f"| {b} | {p.mean():,.0f} | {p.std(ddof=1) / np.sqrt(n):,.0f} | {(p < 0).mean():.2f} | {M['n_fill'][:, i].mean():,.0f} | "
              f"{M['notional'][:, i].mean() / 1e6:.2f}M | {M['edge_fair'][:, i].mean():,.0f} | {M['inventory_pnl'][:, i].mean():,.0f} | "
              f"{M['fees'][:, i].mean():,.0f} | {M['impact_cost'][:, i].mean():,.0f} | {pen.mean():,.0f} | {M['breaches'][:, i].mean():.2f} | "
              f"{int(M['n_errors'][:, i].sum())} | {rank[:, i].mean():.2f} |")
    cands = [b for b in names if not (b[0] == "r" and b[1:].isdigit())]
    print("\nPaired differences (row - column), PnL mean (se, t):")
    for x in cands:
        for y in cands:
            if x < y:
                d = M["pnl"][:, names.index(x)] - M["pnl"][:, names.index(y)]
                se = d.std(ddof=1) / np.sqrt(n)
                print(f"  {x} - {y}: {d.mean():,.0f} ({se:,.0f}, t {d.mean() / se:.1f}); {x} ahead in {(d > 0).mean():.0%} of sessions")
    print("\nAmong the three candidates: share of sessions ranked 1st on PnL / notional / fills")
    for k in ("pnl", "notional", "n_fill"):
        idx = [names.index(b) for b in cands]
        w = np.argmax(M[k][:, idx], 1)
        print(f"  {k:9s} " + ", ".join(f"{b} {(w == j).mean():.0%}" for j, b in enumerate(cands)))
    expected_points(M, names, cands, n_int)


# Kalp's final (F1) vs the R6-settings bot that reproduces our live R6 row, same field, 400 intervals (round7 E46)
F1_VS_R6 = (0.84, 1.98, 2.26)


E46_R6_BOT_400 = (101200.0, 1647.0, 3960000.0)   # R6-settings bot, mixed6 / war x4, 400 int: reproduces live R6 (round7 E46)


def expected_points(M, names, cands, n_int, draws=4000, live_sessions=100, seed=0):
    """Points on the real R6 table (others fixed, quadratic rule): each bot's PnL / fills / notional as ratios to a live-R6
    baseline scale our R6 row. Two baselines:
      relative: Kalp's final / F1_VS_R6, from the full arena means (assumes the final does as well here as in E46's field)
      absolute: E46's R6-settings bot per 400-interval session (only meaningful for 400-interval sessions)
    Bootstrap: draws of `live_sessions` sessions from the arena (live scores the mean over 100); mean PnL <= 0 scores 0."""
    fi = names.index("kalp_final")   # the anchor: Kalp's final must be in the arena
    full_mean = {k: M[k].mean(0) for k in ("pnl", "n_fill", "notional")}
    rel = (full_mean["pnl"][fi] / F1_VS_R6[0], full_mean["n_fill"][fi] / F1_VS_R6[1], full_mean["notional"][fi] / F1_VS_R6[2])
    if rel[0] > 0:
        points_table(M, names, cands, rel, "relative (kalp_final = E46 F1)", draws, live_sessions, seed)
    else:
        print("\nkalp_final mean PnL <= 0: relative anchor undefined")
    if n_int == 400:
        points_table(M, names, cands, E46_R6_BOT_400, "absolute (E46 R6-settings bot, 400 int)", draws, live_sessions, seed)


def points_table(M, names, cands, base, label, draws, live_sessions, seed):
    import pandas as pd
    from r6_points_whatif import points
    t = pd.read_csv(ROOT / "r6" / "total_pnl.csv")
    pnl0 = t.mean_pnl.to_numpy(float); od0 = t.customer_trades.to_numpy(float); nt0 = t.customer_notional.to_numpy(float)
    me = int(np.where(t.team == 3089)[0][0])

    def pts(idx):
        mp, mf, mn = (M[k][idx].mean(0) for k in ("pnl", "n_fill", "notional"))
        out = {}
        for b in cands:
            i = names.index(b)
            if mp[i] <= 0:
                out[b] = (0.0, 0.0, 0.0, mp[i] / base[0], mf[i] / base[1], mn[i] / base[2])
                continue
            p2, o2, n2 = pnl0.copy(), od0.copy(), nt0.copy()
            r = (mp[i] / base[0], mf[i] / base[1], mn[i] / base[2])
            p2[me] *= r[0]; o2[me] *= r[1]; n2[me] *= r[2]
            x, y, z = points(p2, o2, n2)
            out[b] = (x[me], y[me], z[me]) + r
        return out
    n = M["pnl"].shape[0]
    full = pts(np.arange(n))
    rng = np.random.default_rng(seed)
    boot = [pts(rng.integers(n, size=live_sessions)) for _ in range(draws)]
    print(f"\nExpected points, anchor {label}: baseline PnL {base[0]:,.0f}, fills {base[1]:,.0f}, notional {base[2] / 1e6:.2f}M "
          f"(R6 table, others fixed, quadratic rule; R6 actual 3,381). Bootstrap: {draws} draws of {live_sessions} sessions.")
    print("| bot | x PnL | x fills | x notional | PnL pts | volume pts | orders pts | **total** | bootstrap mean | 5-95 % | P(0 points) |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for b in cands:
        f = full[b]
        tot = np.array([sum(d[b][:3]) for d in boot])
        zero = np.mean([d[b][3] <= 0 for d in boot])
        print(f"| {b} | {f[3]:.2f} | {f[4]:.2f} | {f[5]:.2f} | {f[0]:,.0f} | {f[1]:,.0f} | {f[2]:,.0f} | **{sum(f[:3]):,.0f}** | "
              f"{tot.mean():,.0f} | {np.percentile(tot, 5):,.0f}-{np.percentile(tot, 95):,.0f} | {zero:.3f} |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("synth", "holdout")); ap.add_argument("--sessions", type=int, default=300)
    ap.add_argument("--intervals", type=int, default=400); ap.add_argument("--crowd", default="mixed6")
    ap.add_argument("--seed", type=int, default=70000); ap.add_argument("--workers", type=int, default=11)
    ap.add_argument("--out"); ap.add_argument("--report")
    ap.add_argument("--cands", default=None, help='json {name: path | [path, params]}; default: the three team bots')
    a = ap.parse_args()
    if a.report:
        report(a.report, 139 if "holdout" in a.report else a.intervals); sys.exit()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    cands = json.loads(a.cands) if a.cands else CANDS
    jobs = [(a.mode, a.seed + s, a.intervals, a.crowd, cands) for s in range(a.sessions)]
    out = []
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(job, jobs)):
            out.append(r)
            print(f"{a.mode} session {i + 1}/{a.sessions} ({r[2]:.0f}s, elapsed {time.time() - t0:.0f}s)", flush=True)
            if (i + 1) % 10 == 0 or i + 1 == a.sessions:
                json.dump(out, open(a.out, "w"))
    report(a.out, HO.SPLIT - 11 if a.mode == "holdout" else a.intervals)
