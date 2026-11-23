"""Round 8 shared arena (fast engine, round6/sim): candidate bots + a rival crowd in ONE session per seed (same RFQs, one impact
book, random call order), rival quote field `war` x4, R8 customer ids, version_on_trade on. Round 7's decisive test
(round7/analysis/h2h_teammates.py, round7/results/v2_arena_more) with the R8 kit.

    python round8/analysis/arena8.py --mode synth   --sessions 100 --cands round8/fields/arena_v1.json --out round8/results/arena_v1/synth.json
    python round8/analysis/arena8.py --mode holdout --sessions 60  --cands round8/fields/arena_v1.json --out round8/results/arena_v1/holdout.json
    python round8/analysis/arena8.py --report round8/results/arena_v1/synth.json

synth:   generator fitted on the TRAIN half only (intervals 1-150, synth_r8train.json); customers' true accuracies = train roster.
holdout: the real intervals 151-289 replayed (139 intervals); one price path, seeds change hidden limits, order and engine noise.
Every bot gets the TRAIN roster as its customer prior (bots without a `roster` argument get their module ROSTER overwritten).

--solo RIVALS.json: each candidate plays ALONE against fixed rivals (+ the crowd), one session per (seed, candidate), so its
result does not depend on which other candidates are in the run (in the shared mode our variants crowd each other). Rival
names get the prefix "x_". The report then pairs every candidate with the anchor on the same seeds.

Points: the anchor candidate (default bhavay_r8 = the R7 submitted bot) stands for our live R7 row (52.8k, 3,918 orders and
11.6M notional per session). Every candidate's PnL / fills / notional, as ratios to the anchor's in this arena, scale that row,
and the official R7 table is re-scored with the PS rule (others fixed). Bootstrap: draws of 100 arena sessions (live = 100).
"""
import argparse
import copy
import csv
import inspect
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
from round6.sim import run as R  # noqa: E402
from round6.sim.arena_pair import CROWDS, CORES  # noqa: E402
from round6.sim.kit6 import fit_synth  # noqa: E402
from round6.sim.market6 import synth_session, replay_session, ROSTER_R8, TICKS  # noqa: E402
from round8.backtest.backtest import points_for  # noqa: E402

SPLIT, HOR = 150, 6
KEYS = ("pnl", "n_fill", "notional", "edge_fair", "inventory_pnl", "fees", "impact_cost", "ex_units", "breaches", "halted",
        "n_errors", "pen_int", "pen_end", "pen_mr")
LIVE_R7 = {"mean_pnl": 52825.53, "orders": 391844 / 100, "notional": 1161023480.82 / 100}   # our row, per session


class Hist:
    pass


def estimate_roster(K, H, lo, hi):
    r = H.rfqs
    r = r[(r.interval_id >= lo) & (r.interval_id <= hi)]
    t = r.interval_id.to_numpy(); j = r.product_id.map(K.idx).to_numpy(); s = np.where(r.side == "BUY", 1, -1)
    r0 = TICKS * (t - 1); r1 = r0 + TICKS * HOR
    ok = r1 < len(H.P)
    mv = np.sign(H.P[r1[ok], j[ok]] - H.P[r0[ok], j[ok]]); nz = mv != 0
    agree = mv[nz] == s[ok][nz]; cust = r.customer_id.to_numpy()[ok][nz]
    return {c: round(float(agree[cust == c].mean()), 4) for c in sorted(set(cust))}


def window(H, start_int):
    W = Hist()
    W.P = H.P[TICKS * start_int:]
    rf = H.rfqs[H.rfqs.interval_id > start_int].copy()
    rf["interval_id"] = rf["interval_id"] - start_int
    W.rfqs = rf
    return W


_SETUP = {}


def setup():
    if not _SETUP:
        K, H = R.kit("r8")
        Kt = copy.copy(K); Kt.name = "r8train"
        fitp = ROOT / "round6" / "sim" / "synth_r8train.json"
        if not fitp.exists():
            fitp.write_text(json.dumps(fit_synth(K, H, rows=slice(0, TICKS * SPLIT + 1))))
        _SETUP.update(K=K, Kt=Kt, H=H, roster=estimate_roster(K, H, 1, SPLIT - HOR))
    return _SETUP["K"], _SETUP["Kt"], _SETUP["H"], _SETUP["roster"]


def load(path, roster, params=None):
    params = dict(params or {})
    probe = R.load_dealer(path, params)
    if "roster" in inspect.signature(type(probe).__init__).parameters:
        return R.load_dealer(path, {**params, "roster": roster})
    g = type(probe).__init__.__globals__
    if "ROSTER" in g:
        g["ROSTER"].clear(); g["ROSTER"].update(roster)
    return probe


def job(a):
    mode, seed, n_int, crowd, cands, field_scale = a[:6]
    rivals = a[6] if len(a) > 6 else {}
    K, Kt, H, roster = setup()
    if mode == "synth":
        S = synth_session(Kt, n_int, seed, roster=roster, horizon=HOR, rfq_max=K.rfq_max, event_informed=False)
    else:
        S = replay_session(K, window(H, SPLIT), n_int=SPLIT - 11, seed=seed)
    types = R.customer_types(ROSTER_R8)
    bots = []
    for n, v in cands.items():
        path, prm = (v[0], v[1]) if isinstance(v, list) else (v, {})
        bots.append((n, load(path, roster, prm)))
    for n, v in rivals.items():
        path, prm = (v[0], v[1]) if isinstance(v, list) else (v, {})
        bots.append(("x_" + n, load(path, roster, prm)))
    bots += [(f"r{j}", R.load_dealer(CORES["r8"], {**prm, "roster": roster})) for j, prm in enumerate(CROWDS[crowd])]
    t0 = time.time()
    res = R.run_session(K, S, bots, field=R.Field("war", types, seed, field_scale), seed=seed, quote_every="last",
                        horizon=HOR, order_mode="random", version_on_trade=True)
    return seed, {k: {x: float(res[k][x]) for x in KEYS} for k in res}, time.time() - t0


def r7_points(ratios):
    """PS points of our R7 row scaled by (pnl, fills, notional) ratios, other teams as in the official R7 table."""
    rows = list(csv.DictReader(open(ROOT / "r7" / "scoring.csv")))
    table = {r["team"]: {"mean_pnl": float(r["mean_pnl"]), "notional": float(r["customer_notional"]), "orders": float(r["customer_orders"])}
             for r in rows}
    t = table["3089"]
    t["mean_pnl"] *= ratios[0]; t["orders"] *= ratios[1]; t["notional"] *= ratios[2]
    pts = points_for(table, 23)
    place = 1 + sum(1 for k, v in pts.items() if v > pts["3089"])
    return pts["3089"], place


def solo_merge(out):
    """Solo runs: one entry per (seed, candidate) -> one entry per seed with every candidate's own result."""
    by = {}
    for seed, res, dt in out:
        cand = next(k for k in res if not k.startswith("x_") and not (k[0] == "r" and k[1:].isdigit()))
        by.setdefault(seed, {})[cand] = res[cand]
    names = sorted({c for v in by.values() for c in v})
    return [(s, v, 0.0) for s, v in sorted(by.items()) if len(v) == len(names)]


def report(path, anchor="bhavay_r8", draws=2000):
    out = json.load(open(path))
    if path.endswith("solo.json") or "solo" in Path(path).name:
        full = out
        out = solo_merge(out)
        rv = sorted({k for _, res, _ in full for k in res if k.startswith("x_") or (k[0] == "r" and k[1:].isdigit())})
        print("rivals' mean PnL across all solo sessions: " + ", ".join(
            f"{k} {np.mean([res[k]['pnl'] for _, res, _ in full if k in res]):,.0f}" for k in rv))
    names = list(out[0][1]); n = len(out)
    M = {k: np.array([[o[1][b][k] for b in names] for o in out]) for k in KEYS}
    rank = (-M["pnl"]).argsort(1).argsort(1) + 1
    cands = [b for b in names if not (b[0] == "r" and b[1:].isdigit())]
    print(f"{path}: {n} sessions, {len(names)} dealers each ({len(cands)} candidates + crowd)\n")
    print("| bot | mean PnL | se | P(loss) | worst | fills | notional | edge vs fair | inventory | fees | impact | penalties | breaches | halted | PnL rank |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for i, b in enumerate(names):
        p = M["pnl"][:, i]; pen = M["pen_int"][:, i] + M["pen_end"][:, i] + M["pen_mr"][:, i]
        print(f"| {b} | {p.mean():,.0f} | {p.std(ddof=1) / np.sqrt(n):,.0f} | {(p < 0).mean():.2f} | {p.min():,.0f} | "
              f"{M['n_fill'][:, i].mean():,.0f} | {M['notional'][:, i].mean() / 1e6:.2f}M | {M['edge_fair'][:, i].mean():,.0f} | "
              f"{M['inventory_pnl'][:, i].mean():,.0f} | {M['fees'][:, i].mean():,.0f} | {M['impact_cost'][:, i].mean():,.0f} | "
              f"{pen.mean():,.0f} | {M['breaches'][:, i].mean():.2f} | {M['halted'][:, i].mean():.2f} | {rank[:, i].mean():.2f} |")
    if anchor in cands:
        a = names.index(anchor)
        print(f"\nPaired vs {anchor} (PnL diff, se, t) and points on the R7 table (our row scaled by the ratios to {anchor}; "
              f"{anchor} = our live R7 row, 3,008 pts, 5th):")
        print("| bot | diff | se | t | x PnL | x fills | x notional | R7 points | place | bootstrap 5-95 % | P(PnL <= 0 over 100) |")
        print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        rng = np.random.default_rng(0)
        idx_b = [rng.integers(n, size=100) for _ in range(draws if n > 1 else 0)]
        for b in cands:
            i = names.index(b)
            d = M["pnl"][:, i] - M["pnl"][:, a]; se = d.std(ddof=1) / np.sqrt(n) if n > 1 else float("nan")
            rat = lambda ix: tuple(M[k][ix, i].mean() / M[k][ix, a].mean() for k in ("pnl", "n_fill", "notional"))
            r = rat(np.arange(n))
            pts, place = r7_points(r) if r[0] > 0 else (0.0, 23)
            boot = []
            for ix in idx_b[:400]:
                rb = rat(ix)
                boot.append(r7_points(rb)[0] if M["pnl"][ix, i].mean() > 0 and rb[0] > 0 else 0.0)
            band = f"{np.percentile(boot, 5):,.0f}-{np.percentile(boot, 95):,.0f}" if boot else ""
            pz = np.mean([M["pnl"][ix, i].mean() <= 0 for ix in idx_b]) if idx_b else float("nan")
            print(f"| {b} | {d.mean():+,.0f} | {se:,.0f} | {d.mean() / se if se else 0:+.1f} | {r[0]:.2f} | {r[1]:.2f} | {r[2]:.2f} | "
                  f"{pts:,.0f} | {place} | {band} | {pz:.3f} |")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=("synth", "holdout"), default="synth")
    ap.add_argument("--sessions", type=int, default=100)
    ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--crowd", default="mixed6")
    ap.add_argument("--field-scale", type=float, default=4.0)
    ap.add_argument("--seed", type=int, default=880000)
    ap.add_argument("--workers", type=int, default=11)
    ap.add_argument("--cands", help="JSON file or string {name: path | [path, params]}")
    ap.add_argument("--out")
    ap.add_argument("--report")
    ap.add_argument("--anchor", default="bhavay_r8")
    ap.add_argument("--solo", help="JSON file of fixed rivals; each candidate then plays alone against them")
    a = ap.parse_args()
    if a.report:
        report(a.report, a.anchor); return
    cands = json.loads(Path(a.cands).read_text() if a.cands and Path(a.cands).is_file() else a.cands)
    out_path = Path(a.out); out_path.parent.mkdir(parents=True, exist_ok=True)
    done = json.load(open(out_path)) if out_path.is_file() else []
    if a.solo:
        rivals = json.loads(Path(a.solo).read_text())
        seen = {(d[0], next(k for k in d[1] if not k.startswith("x_") and not (k[0] == "r" and k[1:].isdigit()))) for d in done}
        jobs = [(a.mode, a.seed + s, a.intervals, a.crowd, {n: v}, a.field_scale, rivals)
                for s in range(a.sessions) for n, v in cands.items() if (a.seed + s, n) not in seen]
    else:
        seen = {d[0] for d in done}
        jobs = [(a.mode, a.seed + s, a.intervals, a.crowd, cands, a.field_scale) for s in range(a.sessions) if a.seed + s not in seen]
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(job, jobs)):
            done.append(r)
            print(f"{a.mode} {len(done)}/{len(jobs) + len(seen)} (session {r[2]:.0f}s, elapsed {time.time() - t0:.0f}s)", flush=True)
            if (i + 1) % 10 == 0 or i + 1 == len(jobs):
                json.dump(done, open(out_path, "w"))
    report(str(out_path), a.anchor)


if __name__ == "__main__":
    main()
