"""Competition points: the real Round 2 objective (problem statement, "Scoring mechanism").

points = ((N - r) / N)^2 x weight, three rankings with P = 100 for Rounds 1-2:
    net PnL         weight P      teams with a positive average PnL, by average PnL
    customer volume weight P/2    those teams with >= 1 customer trade, by customer notional (summed over the sessions)
    customer orders weight P/2    the same teams, by number of RFQs filled (summed over the sessions)
Dense ranking; ties share the points of the ranks they occupy. A team with zero or negative average PnL
gets nothing from any ranking. Exchange trades earn no volume or order points. N = number of teams (23 in R1).

This module also holds the rival POPULATIONS (22 bots) and `evaluate()`, which plays one candidate bot against
a population in full 23-team sessions (everyone competes for the same RFQs), groups the sessions into rounds
of `sessions` each, scores every round with the formula above and returns the candidate's expected points.

    python round2/sim/points.py BOT [BOT ...] --pop r1like,competitive --rounds 4 --sessions 40
    python round2/sim/points.py BOT:'{"edge": 0.05}' --pop all --rounds 6 --sessions 50 --dump out/pts.json
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import random
import statistics as st
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from round2.sim.r2sim import run_session  # noqa: E402

P = 100.0
OPP = ROOT / "round2" / "opponents"


# ----------------------------------------------------------------------------------------------
# Scoring
# ----------------------------------------------------------------------------------------------
def dense_points(values, n, weight):
    """values {team: score} (higher is better) -> ({team: points}, {team: rank}). Dense ranking."""
    order = sorted(set(values.values()), reverse=True)
    rank = {v: i + 1 for i, v in enumerate(order)}
    pts, rk = {}, {}
    for team, v in values.items():
        r = rank[v]
        k = sum(1 for x in values.values() if x == v)
        pts[team] = sum(((n - (r + j)) / n) ** 2 * weight for j in range(k)) / k
        rk[team] = r
    return pts, rk


def score_round(table, n=None):
    """table {team: (avg_pnl, customer_notional, customer_orders)} -> {team: {"pnl","vol","ord","total", ranks...}}."""
    n = n or len(table)
    elig = {t for t, v in table.items() if round(v[0], 2) > 0}
    a, ra = dense_points({t: round(table[t][0], 2) for t in elig}, n, P) if elig else ({}, {})
    cust = {t for t in elig if table[t][2] >= 1}
    b, rb = dense_points({t: round(table[t][1], 2) for t in cust}, n, P / 2) if cust else ({}, {})
    c, rc = dense_points({t: table[t][2] for t in cust}, n, P / 2) if cust else ({}, {})
    out = {}
    for t in table:
        out[t] = {"pnl": a.get(t, 0.0), "vol": b.get(t, 0.0), "ord": c.get(t, 0.0),
                  "total": a.get(t, 0.0) + b.get(t, 0.0) + c.get(t, 0.0),
                  "rk_pnl": ra.get(t), "rk_vol": rb.get(t), "rk_ord": rc.get(t), "eligible": t in elig}
    return out


# ----------------------------------------------------------------------------------------------
# Rival populations (22 bots each). Seeded, so a population is the same every run.
# ----------------------------------------------------------------------------------------------
def _p(name, **params):
    return (name, str(OPP / f"{name}.py"), params)


def population(name, seed=0):
    r = random.Random(f"{name}-{seed}")
    U = r.uniform
    bots = []
    if name == "r1like":
        # Round 1 as it happened: 5 teams through the mid, ~9 arb-only, a few moderate, a few passive
        bots += [_p("op_r1_lossleader", edge_scale=U(0.4, 1.3), seed=r.randrange(10**6)) for _ in range(5)]
        bots += [_p("op_gap_arb", threshold=U(0.03, 0.09), quote_edge=U(0.3, 0.8)) for _ in range(9)]
        bots += [_p("op_mid_fixed", edge=U(0.03, 0.10), seed=r.randrange(10**6)) for _ in range(2)]
        bots += [_p("op_learner", prior_edge=U(0.05, 0.12)) for _ in range(2)]
        bots += [_p("op_wide_passive", edge=U(0.15, 0.4)) for _ in range(2)]
        bots += [_p("op_skew_mm", edge=U(0.03, 0.08))]
        bots += [_p("op_random_edge", low=0.0, high=U(0.08, 0.2), seed=r.randrange(10**6))]
    elif name == "competitive":
        # everyone has learned that customers matter: tight, rational, learning
        bots += [_p("op_learner", prior_edge=U(0.03, 0.08), min_edge=U(0.0, 0.02)) for _ in range(6)]
        bots += [_p("op_formula_tight", edge=U(0.01, 0.04)) for _ in range(5)]
        bots += [_p("op_mid_fixed", edge=U(0.02, 0.06), seed=r.randrange(10**6)) for _ in range(4)]
        bots += [_p("op_skew_mm", edge=U(0.02, 0.06)) for _ in range(3)]
        bots += [_p("op_gap_arb", threshold=U(0.03, 0.08)) for _ in range(3)]
        bots += [_p("op_r1_lossleader", edge_scale=U(0.1, 0.4), seed=r.randrange(10**6))]
    elif name == "hogwar":
        # a volume war: many teams buy flow through the mid, the rest arb
        bots += [_p("op_r1_lossleader", edge_scale=U(0.3, 1.6), seed=r.randrange(10**6)) for _ in range(9)]
        bots += [_p("op_learner", prior_edge=U(0.0, 0.05), min_edge=U(-0.03, 0.0)) for _ in range(3)]
        bots += [_p("op_gap_arb", threshold=U(0.03, 0.08)) for _ in range(7)]
        bots += [_p("op_formula_tight", edge=U(-0.01, 0.02)) for _ in range(3)]
    elif name == "sleepy":
        # an easy field: mostly wide quoters and arb-only teams
        bots += [_p("op_gap_arb", threshold=U(0.03, 0.09)) for _ in range(10)]
        bots += [_p("op_wide_passive", edge=U(0.15, 0.35)) for _ in range(5)]
        bots += [_p("op_mid_fixed", edge=U(0.06, 0.15), seed=r.randrange(10**6)) for _ in range(4)]
        bots += [_p("op_random_edge", low=0.02, high=U(0.1, 0.25), seed=r.randrange(10**6)) for _ in range(3)]
    elif name == "arbheavy":
        # most of the field harvests the exchange gaps; PnL ranks are decided by arb quality
        bots += [_p("op_gap_arb", c_size=r.choice([10, 15, 25]), d_size=r.choice([10, 15, 25]), e_size=r.choice([8, 10, 20]),
                    threshold=U(0.02, 0.08), quote_edge=U(0.2, 0.6)) for _ in range(12)]
        bots += [_p("op_mid_fixed", edge=U(0.04, 0.10), seed=r.randrange(10**6)) for _ in range(4)]
        bots += [_p("op_learner", prior_edge=U(0.04, 0.09)) for _ in range(3)]
        bots += [_p("op_wide_passive", edge=U(0.15, 0.3)) for _ in range(3)]
    elif name == "tightmm":
        # everyone tight and rational: a customer-flow price war without loss-leaders
        bots += [_p("op_formula_tight", edge=U(0.0, 0.025)) for _ in range(6)]
        bots += [_p("op_learner", prior_edge=U(0.02, 0.05), min_edge=U(0.0, 0.01)) for _ in range(6)]
        bots += [_p("op_skew_mm", edge=U(0.01, 0.03)) for _ in range(4)]
        bots += [_p("op_mid_fixed", edge=U(0.01, 0.03), seed=r.randrange(10**6)) for _ in range(4)]
        bots += [_p("op_gap_arb", threshold=U(0.03, 0.07)) for _ in range(2)]
    else:
        raise ValueError(f"unknown population {name!r}")
    return [(f"r{i + 1:02d}_{b[0][3:]}", b[1], b[2]) for i, b in enumerate(bots)]


POPULATIONS = ("r1like", "competitive", "hogwar", "sleepy", "arbheavy", "tightmm")


# ----------------------------------------------------------------------------------------------
# Evaluation
# ----------------------------------------------------------------------------------------------
def _session(args):
    cand, pop, seed, kw = args
    res = run_session([cand] + pop, seed=seed, field="none", **kw)
    return seed, {lab: (d["pnl"], d["cust_notional"], d["cust_trades"], d["stopped"], d["penalties"], d["edge_fair"])
                  for lab, d in res["dealers"].items()}


def evaluate(candidates, pops=("r1like",), rounds=4, sessions=40, seed0=1, jobs=0, intervals=20, rfqs=50,
             limit_offset=(0.03, 0.30), toxic=None, source="synth", progress=None):
    """candidates: [(label, path, params)]. Returns {pop: {label: {...mean points, components, per-round totals...}}}."""
    jobs = jobs or max(1, (os.cpu_count() or 2) - 1)
    kw = dict(intervals=intervals, rfqs=rfqs, limit_offset=limit_offset, toxic=toxic, source=source)
    tasks, meta = [], []
    for pname in pops:
        pop = population(pname)
        for cand in candidates:
            for k in range(rounds * sessions):
                seed = seed0 + k
                kw_s = dict(kw)
                if source == "replay":
                    kw_s["start_row"] = (seed * 97) % 996
                tasks.append((cand, pop, seed, kw_s)); meta.append((pname, cand[0], k // sessions))
    done = 0
    results = []
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        for r in ex.map(_session, tasks, chunksize=2):
            results.append(r); done += 1
            if progress and done % 20 == 0:
                progress(done, len(tasks))
    # group: (pop, candidate, round) -> list of per-session dicts
    grp = {}
    for (pname, cl, rd), (seed, dealers) in zip(meta, results):
        grp.setdefault((pname, cl, rd), []).append(dealers)
    out = {}
    for (pname, cl, rd), sess in sorted(grp.items()):
        labels = list(sess[0])
        table = {}
        for lab in labels:
            pn = [s[lab][0] for s in sess]
            table[lab] = (sum(pn) / len(pn), sum(s[lab][1] for s in sess), sum(s[lab][2] for s in sess))
        sc = score_round(table, n=len(labels))
        me = sc[cl]
        o = out.setdefault(pname, {}).setdefault(cl, {"rounds": []})
        o["rounds"].append({**me, "avg_pnl": table[cl][0], "notional": table[cl][1], "orders": table[cl][2],
                            "stopped": sum(1 for s in sess if s[cl][3]), "penalties": st.mean(s[cl][4] for s in sess),
                            "edge": st.mean(s[cl][5] for s in sess)})
    for pname, d in out.items():
        for cl, o in d.items():
            rs = o["rounds"]
            for k in ("pnl", "vol", "ord", "total", "avg_pnl", "notional", "orders", "edge", "penalties"):
                o[k] = st.mean(r[k] for r in rs)
            o["total_sd"] = st.pstdev([r["total"] for r in rs]) if len(rs) > 1 else 0.0
            o["total_min"] = min(r["total"] for r in rs)
            o["eligible_pct"] = 100 * sum(r["eligible"] for r in rs) / len(rs)
            o["rk"] = {k: st.mean(r[k] for r in rs if r[k] is not None) if any(r[k] is not None for r in rs) else None
                       for k in ("rk_pnl", "rk_vol", "rk_ord")}
    return out


def parse_bot(spec):
    path, _, params = spec.partition(":{")
    params = json.loads("{" + params) if params else {}
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"bot file not found: {path}")
    label = p.stem + ("" if not params else " " + json.dumps(params, separators=(",", ":")))
    return label, str(p.resolve()), params


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--pop", default="r1like", help=f"comma list from {POPULATIONS}, or 'all'")
    ap.add_argument("--rounds", type=int, default=4, help="simulated rounds per (bot, population)")
    ap.add_argument("--sessions", type=int, default=40, help="sessions per round (the real round has 100)")
    ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--toxic", default="", help="a name from run.TOXIC, e.g. heavy")
    ap.add_argument("--source", default="synth")
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--dump", default="")
    a = ap.parse_args()
    pops = POPULATIONS if a.pop == "all" else tuple(a.pop.split(","))
    toxic = None
    if a.toxic:
        from round2.sim.run import TOXIC
        toxic = TOXIC[a.toxic]
    bots = [parse_bot(b) for b in a.bots]
    last = [0]

    def prog(d, t):
        if d - last[0] >= max(1, t // 20):
            last[0] = d
            print(f"\r  {d}/{t} sessions", end="", flush=True, file=sys.stderr)
    res = evaluate(bots, pops, a.rounds, a.sessions, a.seed0, a.jobs, toxic=toxic, source=a.source, progress=prog)
    print(file=sys.stderr)
    print(f"{a.rounds} rounds x {a.sessions} sessions per (bot, population); 23 teams; points per round, max 200")
    for pname in pops:
        print(f"\n[population {pname}]")
        print(f"{'bot':<44}{'POINTS':>7}{'sd':>6}{'min':>6}{'pnl':>6}{'vol':>6}{'ord':>6}{'avgPnL':>8}{'orders':>8}{'rkP':>5}{'rkV':>5}{'rkO':>5}{'elig%':>6}")
        for cl, o in sorted(res[pname].items(), key=lambda kv: -kv[1]["total"]):
            rk = o["rk"]
            f = lambda x: f"{x:.0f}" if x is not None else "-"
            print(f"{cl[:44]:<44}{o['total']:>7.1f}{o['total_sd']:>6.1f}{o['total_min']:>6.1f}{o['pnl']:>6.1f}{o['vol']:>6.1f}"
                  f"{o['ord']:>6.1f}{o['avg_pnl']:>8.1f}{o['orders']:>8.0f}{f(rk['rk_pnl']):>5}{f(rk['rk_vol']):>5}{f(rk['rk_ord']):>5}{o['eligible_pct']:>6.0f}")
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        json.dump(res, open(a.dump, "w"))
        print(f"\nsaved {a.dump}")


if __name__ == "__main__":
    main()
