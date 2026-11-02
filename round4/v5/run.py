"""V5 research arena: candidates in SHARED sessions with generated rivals, across scenarios and populations.

    python -m round4.v5.run --bots v5=round4/strategies/raj_r4_v5.py harsh=round4/strategies/harsh_r4_v1.py \
        v4=round4/strategies/raj_r4_v4.py --scen local,kalp_total --pops competitive,volwar,hogwar \
        --sessions 8 --seed 1000000 --out out/v5/sel1.json

A bot is LABEL=PATH or LABEL=PATH:{json params}. --field team (default): the bots + rivals of the population up to
23 seats; --field strong: also adds perturbed copies of Harsh v1 and V4 as rivals (an arb-aware field).
Scores per cell over the cell's sessions (a "round"): squared PDF rule (round4/sim/points.py) and the observed linear
rule (round4/benchmarks/harsh_comparison/report.py). Seeds: selection >= 1,000,000, validation >= 2,000,000.
Only train-fitted simulators are used; no history rows are read here.
"""
import os
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")            # one BLAS thread per worker process (else 4 workers oversubscribe)
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import statistics
import time

import numpy as np

from round4.sim import points as P
from round4.v5 import scenarios as SC

ROOT = Path(__file__).resolve().parents[2]
STRONG = [  # perturbed team bots as rivals (labels must not clash with candidates)
    ("xs_harsh_a", "round4/strategies/harsh_r4_v1.py", {"spend_fraction": 0.25, "horizon": 8.0}),
    ("xs_harsh_b", "round4/strategies/harsh_r4_v1.py", {"subsidy_cash": 4.0, "rank_target": 1.0}),
    ("xs_v4_a", "round4/strategies/raj_r4_v4.py", {"gross_limit": 4000000.0, "subsidy_fraction": 0.3}),
]


def observed_linear(stats):
    out = {k: 0.0 for k in stats}
    positive = [k for k in stats if round(stats[k][0], 2) > 0]
    for m, keys, weight in ((0, list(stats), 1000.0), (1, positive, 500.0), (2, positive, 500.0)):
        denom = len(keys)
        keys = sorted(keys, key=lambda k: round(stats[k][m], 2), reverse=True)
        i = 0
        while i < len(keys):
            j = i + 1
            while j < len(keys) and round(stats[keys[j]][m], 2) == round(stats[keys[i]][m], 2):
                j += 1
            share = sum(weight * (denom - r) / denom for r in range(i, j)) / (j - i)
            for k in keys[i:j]:
                out[k] += share
            i = j
    return out


def parse_bot(s):
    label, _, rest = s.partition("=")
    path, _, prm = rest.partition(":{")
    return label, path, json.loads("{" + prm) if prm else {}


def task(t):
    scen, pop, seed, bots, field, intervals = t
    rivals = P.population(pop, n=23 - len(bots) - (len(STRONG) if field == "strong" else 0), income=200.0)
    seats = [(n, str(ROOT / p), prm) for n, p, prm in bots]
    if field == "strong":
        seats += [(n, str(ROOT / p), prm) for n, p, prm in STRONG]
    seats += rivals
    k = seed % len(seats)
    seats = seats[k:] + seats[:k]
    t0 = time.time()
    r = SC.run_session(seats, seed=seed, scenario=scen, intervals=intervals)
    keep = {n: {kk: v for kk, v in d.items() if kk not in ("final_pos",)} for n, d in r["dealers"].items()}
    return scen, pop, seed, keep, time.time() - t0


def summarize(rows, names):
    teams = list(rows[0])
    table = {n: (statistics.mean(r[n]["pnl"] + r[n].get("extra", 0.0) for r in rows),
                 sum(r[n]["cust_notional"] for r in rows), sum(r[n]["cust_trades"] for r in rows)) for n in teams}
    sq = P.score_round(table)
    lin = observed_linear(table)
    out = {}
    for n in names:
        rs = [r[n] for r in rows]
        out[n] = {"pnl": table[n][0], "pnl_sd": statistics.pstdev([x["pnl"] for x in rs]),
                  "losses": sum(x["pnl"] < 0 for x in rs), "orders": table[n][2] / len(rows),
                  "notional": table[n][1] / len(rows), "sq": sq[n]["total"], "lin": lin[n],
                  "rk": (sq[n]["rk_pnl"], sq[n]["rk_vol"], sq[n]["rk_ord"]),
                  "exch_pnl": statistics.mean(x.get("exch_pnl", 0.0) for x in rs),
                  "edge_fair": statistics.mean(x.get("edge_fair", 0.0) for x in rs),
                  "fees": statistics.mean(x["fees"] for x in rs), "pen": sum(x["penalties"] for x in rs),
                  "stops": sum(bool(x["stopped"]) for x in rs), "max_ms": max(x["max_call_ms"] for x in rs)}
    best_rival = max((t for t in teams if t not in names), key=lambda t: table[t][2])
    return {"sessions": len(rows), "bots": out, "best_rival_orders": table[best_rival][2] / len(rows)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bots", nargs="+", required=True)
    ap.add_argument("--scen", default="local")
    ap.add_argument("--pops", default="competitive")
    ap.add_argument("--field", default="team", choices=("team", "strong"))
    ap.add_argument("--sessions", type=int, default=4)
    ap.add_argument("--seed", type=int, default=1_000_000)
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    bots = [parse_bot(b) for b in a.bots]
    names = [b[0] for b in bots]
    tasks = [(s, p, a.seed + i, bots, a.field, a.intervals) for s in a.scen.split(",") for p in a.pops.split(",")
             for i in range(a.sessions)]
    res = []
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        for r in ex.map(task, tasks):
            res.append(r)
    cells = {}
    for scen, pop, seed, d, _ in res:
        cells.setdefault((scen, pop), []).append(d)
    report = {}
    print(f"{len(tasks)} sessions in {time.time() - t0:.0f} s; field={a.field}; seeds {a.seed}..{a.seed + a.sessions - 1}")
    hdr = f"{'cell':26s} {'bot':10s} {'sq':>7s} {'lin':>7s} {'pnl':>9s} {'sd':>7s} {'L':>2s} {'orders':>7s} {'notional':>10s} {'ranks':>10s} {'exchPnL':>8s} {'edgeF':>8s} {'fees':>7s} {'ms':>5s}"
    print(hdr)
    for (scen, pop), rows in cells.items():
        s = summarize(rows, names)
        report[f"{scen}/{pop}"] = s
        for n, v in s["bots"].items():
            print(f"{scen + '/' + pop:26s} {n:10s} {v['sq']:7.0f} {v['lin']:7.0f} {v['pnl']:9.0f} {v['pnl_sd']:7.0f} {v['losses']:2d} "
                  f"{v['orders']:7.0f} {v['notional'] / 1e6:9.2f}m {str(v['rk']):>10s} {v['exch_pnl']:8.0f} {v['edge_fair']:8.0f} "
                  f"{v['fees']:7.0f} {v['max_ms']:5.0f}" + (f" STOP{v['stops']}" if v["stops"] else "") + (f" PEN{v['pen']:.0f}" if v["pen"] else ""))
        print(f"{'':26s} best rival orders/session {s['best_rival_orders']:.0f}")
    agg = {}
    for c, s in report.items():
        for n, v in s["bots"].items():
            agg.setdefault(n, []).append((v["sq"], v["lin"], v["pnl"]))
    print("MEAN over cells: " + "  ".join(f"{n}: sq {np.mean([x[0] for x in v]):.0f} lin {np.mean([x[1] for x in v]):.0f} "
                                         f"pnl {np.mean([x[2] for x in v]):.0f}" for n, v in agg.items()))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({"args": vars(a), "report": report,
                                           "sessions": [(s, p, sd, d) for s, p, sd, d, _ in res]}, default=str))


if __name__ == "__main__":
    main()
