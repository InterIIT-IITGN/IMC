"""Candidate-independent evaluation matrix: every candidate plays the SAME fixed strong field on the SAME seeds.

Field per session: the candidate + Harsh v1 + V4 (= Kalp's final) + a perturbed Harsh + an uncapped V4 + 18 generated
rivals (population alternates competitive / hogwar by seed), 23 seats, rotated. Scenarios from round4/v5/scenarios.py
(train-fitted generators). Optional Raj-generator cells (round4/sim/synthetic.py: candidate + Harsh + V4, 3 seats).

    python -m round4.v5.matrix --cands harsh=round4/strategies/harsh_r4_v1.py v5=round4/strategies/raj_r4_v5.py \
        --scen local,kalp_total,walk --sessions 4 --seed 5000000 --raj fit,basis_walk --out out/v5/matrix.json

Per candidate: squared points per cell (the cell's sessions form one scored round), mean / sd / min over cells and
mean - sd; mean per-session PnL and its sd per cell. Paired seeds across candidates.
"""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import statistics as st
import time

from round4.sim import points as P
from round4.sim.arena import run_session as raj_run, scores as raj_scores
from round4.v5 import scenarios as SC

ROOT = Path(__file__).resolve().parents[2]
FIELD = [("opp_harsh", "round4/strategies/harsh_r4_v1.py", {}),
         ("opp_v4", "round4/strategies/raj_r4_v4.py", {}),
         ("opp_harsh_b", "round4/strategies/harsh_r4_v1.py", {"subsidy_cash": 4.0, "rank_target": 1.0}),
         ("opp_v4_a", "round4/strategies/raj_r4_v4.py", {"gross_limit": 4000000.0, "subsidy_fraction": 0.3})]


def parse(s):
    label, _, rest = s.partition("=")
    path, _, prm = rest.partition(":{")
    return label, path, json.loads("{" + prm) if prm else {}


def job(t):
    kind, cand, scen, seed = t
    label, path, prm = cand
    if kind == "raj":
        bots = [{"name": "cand", "path": path, "params": prm},
                {"name": "opp_harsh", "path": "round4/strategies/harsh_r4_v1.py", "params": {}},
                {"name": "opp_v4", "path": "round4/strategies/raj_r4_v4.py", "params": {}}]
        r = raj_run(bots, start=0, seed=seed, intervals=100, rotate=seed % 3, source="synth", scenario=scen, rfqs=50)
        return kind, label, scen, seed, {k: {"pnl": v["pnl"], "cust_trades": v["customer_trades"],
                                             "cust_notional": v["customer_notional"], "extra": 0.,
                                             "stopped": v["stopped"], "max_call_ms": v["max_call_ms"],
                                             "penalties": v["penalties_paid"]} for k, v in r["dealers"].items()}
    pop = "competitive" if seed % 2 == 0 else "hogwar"
    seats = [("cand", str(ROOT / path), prm)] + [(n, str(ROOT / p), q) for n, p, q in FIELD]
    seats += P.population(pop, n=23 - len(seats), income=200.0)
    k = seed % len(seats)
    seats = seats[k:] + seats[:k]
    r = SC.run_session(seats, seed=seed, scenario=scen, intervals=100)
    keep = {n: {kk: d[kk] for kk in ("pnl", "cust_trades", "cust_notional", "extra", "stopped", "max_call_ms", "penalties")}
            for n, d in r["dealers"].items()}
    return kind, label, scen, seed, keep


def score(rows, n_teams):
    table = {n: (st.mean(r[n]["pnl"] + r[n].get("extra", 0.) for r in rows), sum(r[n]["cust_notional"] for r in rows),
                 sum(r[n]["cust_trades"] for r in rows)) for n in rows[0]}
    if n_teams == 3:
        sq = raj_scores({n: {"mean_pnl": v[0], "customer_notional": v[1], "customer_trades": v[2]} for n, v in table.items()})
        return {n: v["total_points"] for n, v in sq.items()}, table
    s = P.score_round(table)
    return {n: v["total"] for n, v in s.items()}, table


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cands", nargs="+", required=True)
    ap.add_argument("--scen", default="local,kalp_total")
    ap.add_argument("--raj", default="")
    ap.add_argument("--sessions", type=int, default=4)
    ap.add_argument("--raj_sessions", type=int, default=6)
    ap.add_argument("--seed", type=int, default=5_000_000)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    cands = [parse(c) for c in a.cands]
    tasks = []
    for c in cands:
        for s in [x for x in a.scen.split(",") if x]:
            tasks += [("sim", c, s, a.seed + i) for i in range(a.sessions)]
        for s in [x for x in a.raj.split(",") if x]:
            tasks += [("raj", c, s, a.seed + 500 + i) for i in range(a.raj_sessions)]
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        res = list(ex.map(job, tasks))
    print(f"{len(tasks)} sessions in {time.time() - t0:.0f} s; seeds {a.seed}..; field: candidate + {[f[0] for f in FIELD]} + rivals")
    cells = {}
    for kind, label, scen, seed, d in res:
        cells.setdefault((label, kind, scen), []).append(d)
    report = {}
    scen_order = [("sim", s) for s in a.scen.split(",") if s] + [("raj", s) for s in a.raj.split(",") if s]
    print(f"{'candidate':12s} " + " ".join(f"{(k[0] + ':' if k[0] == 'raj' else '') + k[1]:>12s}" for k in scen_order)
          + f" {'mean':>6s} {'sd':>5s} {'min':>5s} {'mean-sd':>7s} | PnL mean / mean session sd")
    for label, _, _ in cands:
        pts, pnls, sds, opp = [], [], [], []
        for kind, s in scen_order:
            rows = cells[(label, kind, s)]
            sc, table = score(rows, 3 if kind == "raj" else 23)
            pts.append(sc["cand"])
            pnls.append(table["cand"][0])
            sds.append(st.pstdev([r["cand"]["pnl"] for r in rows]))
            report.setdefault(label, {})[f"{kind}:{s}"] = {
                "points": sc["cand"], "pnl": table["cand"][0], "pnl_sd": sds[-1],
                "orders": table["cand"][2] / len(rows), "notional": table["cand"][1] / len(rows),
                "opp_points": {k: sc[k] for k in sc if k.startswith("opp_")},
                "stops": sum(bool(r["cand"]["stopped"]) for r in rows), "penalties": sum(r["cand"]["penalties"] for r in rows),
                "max_ms": max(r["cand"]["max_call_ms"] for r in rows)}
        m, sd = st.mean(pts), st.pstdev(pts)
        report[label]["_agg"] = {"mean": m, "sd": sd, "min": min(pts), "mean_minus_sd": m - sd,
                                 "pnl_mean": st.mean(pnls), "pnl_session_sd": st.mean(sds)}
        print(f"{label:12s} " + " ".join(f"{p:12.0f}" for p in pts) + f" {m:6.0f} {sd:5.0f} {min(pts):5.0f} {m - sd:7.0f}"
              f" | {st.mean(pnls):8.0f} / {st.mean(sds):6.0f}")
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({"args": vars(a), "report": report,
                                           "sessions": [(k, l, s, sd, d) for k, l, s, sd, d in res]}, default=str))


if __name__ == "__main__":
    main()
