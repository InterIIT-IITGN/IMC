"""Round 4 competition points: plays candidate bot(s) as team(s) among N = 23 teams against 22 rival bots in shared sessions.

Scoring (root CLAUDE.md, "THE OBJECTIVE IS POINTS"): P = 1,000 for Round 4; three dense rankings, each scored ((N - r) / N)^2 x weight
with r = 0 for 1st (1st gets the full weight), N = number of teams:
    net PnL         weight P     teams with a positive average PnL over the sessions, ranked by that average
    customer volume weight P/2   those teams that also had >= 1 customer trade, by customer notional (qty x price) summed over sessions
    customer orders weight P/2   the same teams, by number of RFQs filled summed over the sessions
Zero or negative average PnL = nothing from any ranking. Max 2,000. Exchange trades earn no volume / orders points.

A "round" is `--sessions` sessions (the real round has many more); each round is scored once and the table shows the mean over
`--rounds` rounds. Rivals: RivalDealer populations below (22 bots, seeded); a rival's PnL for scoring is its simulated PnL plus its
`side_income` draw (an arb / trend book that is not simulated, so that volume-hungry rivals can stay eligible as they did in R1/R3).

    python round5/hem/sim/points.py BOT [BOT ...] --pop naive,competitive,volwar,sleepy --rounds 3 --sessions 30
    python round5/hem/sim/points.py 'round5/hem/strategies/x.py:{"edge": 0.05}' --source synth,replay --limits abs,vol --customers default
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import random
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from round5.hem.sim import r5sim as S  # noqa: E402
from round5.hem.sim.splits import MAX_HOLDOUT_INTERVALS  # noqa: E402

P = 1000.0
N_TEAMS = 23
INCOME = 200.0        # scale of the rivals' unsimulated side books, PnL per session (see population())
POPULATIONS = ("naive", "competitive", "volwar", "sleepy", "hogwar")


# ----------------------------------------------------------------------------------------------
# Scoring
# ----------------------------------------------------------------------------------------------
def dense_points(values, n, weight):
    """values {team: score} (higher is better) -> ({team: points}, {team: place}). As eval/points/official_points.py rank_points:
    r = 0 for the best team, ties share the points of the ranks they occupy. place is 1-based."""
    order = sorted(values, key=lambda t: -values[t])
    pts, rk, i = {}, {}, 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        share = weight * sum(((n - r) / n) ** 2 for r in range(i, j + 1)) / (j - i + 1)
        for t in order[i:j + 1]:
            pts[t], rk[t] = share, i + 1
        i = j + 1
    return pts, rk


def score_round(table, n=None, weight=None):
    """table {team: (avg_pnl, customer_notional, customer_orders)} -> {team: {pnl, vol, ord, total, rk_pnl, rk_vol, rk_ord, eligible}}.
    rk_* are 1-based places (1 = best), points use r = place - 1."""
    n = n or len(table)
    w = P if weight is None else weight
    elig = {t for t, v in table.items() if round(v[0], 2) > 0}
    a, ra = dense_points({t: round(table[t][0], 2) for t in elig}, n, w) if elig else ({}, {})
    cust = {t for t in elig if table[t][2] >= 1}
    b, rb = dense_points({t: round(table[t][1], 2) for t in cust}, n, w / 2) if cust else ({}, {})
    c, rc = dense_points({t: table[t][2] for t in cust}, n, w / 2) if cust else ({}, {})
    out = {}
    for t in table:
        out[t] = {"pnl": a.get(t, 0.0), "vol": b.get(t, 0.0), "ord": c.get(t, 0.0),
                  "total": a.get(t, 0.0) + b.get(t, 0.0) + c.get(t, 0.0),
                  "rk_pnl": ra.get(t), "rk_vol": rb.get(t), "rk_ord": rc.get(t), "eligible": t in elig}
    return out


# ----------------------------------------------------------------------------------------------
# Rival populations (22 bots each). Edges are in units of the product's per-interval vol (see RivalDealer).
# ----------------------------------------------------------------------------------------------
def population(name, n=N_TEAMS - 1, seed=0, income=INCOME):
    """n RivalDealer specs (label, class, params), seeded. About 85% of the rivals also carry a side book (arb, trend, other
    products) that we do not simulate: a per-session PnL draw with mean U(0.2, 1.0) x income and sd 0.3 x mean, so that most
    rivals are PnL-positive and eligible, as in Rounds 1-3 (22 of 23 teams were positive every round). Only the PnL ranking
    depends on `income`; eligibility, volume and orders ranks hardly do."""
    r = random.Random(f"{name}-{seed}")
    U = r.uniform
    spec = []

    def add(k, **kw):
        for _ in range(k):
            spec.append({kk: (vv() if callable(vv) else vv) for kk, vv in kw.items()})
    hedge = lambda: r.choice([0.0, 0.0, 0.25, 0.5])           # most teams trade back to (near) flat, as the starter does
    capf = lambda: r.choice([None, 0.15, 0.3])                # some formula-pricers cap their distance from the exchange price
    sloppy = lambda: r.choice([None, 0.5, 0.75])               # a few keep inventory
    if name == "naive":           # R1-like: a few loss-leaders through the exchange price, a tight crowd, many wide quoters
        add(3, ref="exchange", lo=lambda: U(-0.14, -0.05), hi=lambda: U(-0.04, 0.0), hedge_frac=hedge)
        add(8, ref="exchange", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.04, 0.10), skew=lambda: U(0, 0.3), hedge_frac=hedge)
        add(3, ref="formula", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.03, 0.08), skew=lambda: U(0, 0.3), hedge_frac=hedge,
            base_cap=capf)
        add(8, ref="exchange", lo=lambda: U(0.08, 0.2), hi=lambda: U(0.2, 0.4), hedge_frac=sloppy)
    elif name == "competitive":   # everyone prices tight, off the formula, knows the customer types, hedges
        add(8, ref="formula", lo=lambda: U(0.0, 0.015), hi=lambda: U(0.02, 0.05), skew=lambda: U(0.05, 0.3), hedge_frac=hedge,
            smart_extra=lambda: U(0.05, 0.15), dumb_extra=lambda: U(-0.03, 0.0), base_cap=capf)
        add(6, ref="exchange", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.03, 0.08), skew=lambda: U(0.0, 0.3), hedge_frac=hedge,
            smart_extra=lambda: U(0.0, 0.1))
        add(4, ref="formula", lo=lambda: U(0.02, 0.05), hi=lambda: U(0.06, 0.12), skew=lambda: U(0.0, 0.3), hedge_frac=hedge, base_cap=capf)
        add(4, ref="exchange", lo=lambda: U(0.08, 0.15), hi=lambda: U(0.2, 0.3), hedge_frac=sloppy)
    elif name == "volwar":        # volume/orders teams: pay a bonus per order and fund it from a side book so they stay eligible
        add(6, ref="formula", lo=lambda: U(-0.03, 0.0), hi=lambda: U(0.0, 0.03), order_bonus=lambda: U(0.05, 0.4),
            hedge_frac=lambda: r.choice([0.0, 0.25]), smart_extra=lambda: U(0.0, 0.1), base_cap=capf, side_income=lambda: (U(0.75, 3.0) * income, 0.5 * income))
        add(8, ref="formula", lo=lambda: U(0.0, 0.015), hi=lambda: U(0.02, 0.05), skew=lambda: U(0.05, 0.3), hedge_frac=hedge,
            smart_extra=lambda: U(0.05, 0.15), base_cap=capf)
        add(5, ref="exchange", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.03, 0.08), skew=lambda: U(0.0, 0.3), hedge_frac=hedge)
        add(3, ref="exchange", lo=lambda: U(0.08, 0.15), hi=lambda: U(0.2, 0.3), hedge_frac=sloppy)
    elif name == "sleepy":
        add(8, ref="exchange", lo=lambda: U(0.05, 0.12), hi=lambda: U(0.15, 0.3), hedge_frac=sloppy)
        add(8, ref="exchange", lo=lambda: U(0.1, 0.2), hi=lambda: U(0.25, 0.5), hedge_frac=sloppy)
        add(6, ref="exchange", lo=lambda: U(0.02, 0.06), hi=lambda: U(0.08, 0.15), hedge_frac=hedge)
    elif name == "hogwar":        # a volume war: loss-leaders everywhere
        add(10, ref="exchange", lo=lambda: U(-0.2, -0.05), hi=lambda: U(-0.05, 0.0), hedge_frac=hedge,
            side_income=lambda: (U(0.75, 2.5) * income, 0.5 * income))
        add(6, ref="formula", lo=lambda: U(-0.02, 0.01), hi=lambda: U(0.02, 0.05), skew=lambda: U(0.0, 0.3), hedge_frac=hedge,
            base_cap=capf)
        add(6, ref="exchange", lo=lambda: U(0.05, 0.1), hi=lambda: U(0.1, 0.25), hedge_frac=sloppy)
    else:
        raise ValueError(f"unknown population {name!r}; choose from {POPULATIONS}")
    spec = (spec * 2)[:n]
    for kw in spec:
        if "side_income" not in kw and r.random() < 0.85:
            m = U(0.2, 1.0) * income
            kw["side_income"] = (m, 0.3 * m)
    return [(f"r{i + 1:02d}", S.RivalDealer, {**kw, "seed": r.randrange(10 ** 6)}) for i, kw in enumerate(spec)]


# ----------------------------------------------------------------------------------------------
# Evaluation
# ----------------------------------------------------------------------------------------------
def parse_bot(spec):
    """'path.py' or 'path.py:{"param": value}' -> (label, absolute path, params)."""
    path, _, prm = spec.partition(":{")
    prm = json.loads("{" + prm) if prm else {}
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"bot file not found: {path}")
    return p.stem + ("" if not prm else " " + json.dumps(prm, separators=(",", ":"))), str(p.resolve()), prm


def session_kw(source, seed, limits, customers, intervals):
    """source "synth" = synthetic mode; "replay" = holdout mode (rows 2401-3000 only, so sessions are capped at
    splits.MAX_HOLDOUT_INTERVALS intervals; a short-window diagnostic)."""
    if source == "replay":
        intervals = min(intervals, MAX_HOLDOUT_INTERVALS)
    return dict(seed=seed, source=source, limit_mode=limits, customers=customers, intervals=intervals, split="holdout")


def _session(args):
    bots, kw = args
    res = S.run_session(bots, detail=False, **kw)
    for lab, d in res["dealers"].items():
        if d["stopped"] and not d.get("rival"):
            print(f"  STOPPED {lab} seed {kw.get('seed')}: {d['stopped']} (max call {d.get('max_call_ms')} ms, slow {d.get('slow')})", flush=True)
    return {lab: (d["pnl"] + d["extra"], d["cust_notional"], d["cust_trades"], bool(d["stopped"]), d["penalties"])
            for lab, d in res["dealers"].items()}


def run_tasks(tasks, jobs=0, progress=None):
    jobs = jobs or (os.cpu_count() or 2)
    out = []
    if jobs == 1:
        for i, t in enumerate(tasks, 1):
            out.append(_session(t))
            if progress:
                progress(i, len(tasks))
        return out
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        for i, r in enumerate(ex.map(_session, tasks, chunksize=1), 1):
            out.append(r)
            if progress:
                progress(i, len(tasks))
    return out


def evaluate(cands, pops=("competitive",), sources=("synth",), limits=("abs",), customers="default", rounds=3, sessions=30,
             seed0=1, jobs=0, intervals=S.INTERVALS, progress=None, income=INCOME):
    """cands [(label, path, params)] all play in the SAME sessions with 23 - len(cands) rivals.
    -> {(pop, source, limit): {label: [round dicts]}} where a round dict has points, ranks, avg_pnl, orders, notional..."""
    tasks, meta = [], []
    for pname in pops:
        rivals = population(pname, n=N_TEAMS - len(cands), income=income)
        for src in sources:
            for lim in limits:
                for k in range(rounds * sessions):
                    kw = session_kw(src, seed0 + k, lim, customers, intervals)
                    tasks.append((list(cands) + rivals, kw))
                    meta.append(((pname, src, lim), k // sessions))
    results = run_tasks(tasks, jobs, progress)
    grp = {}
    for key, d in zip(meta, results):
        grp.setdefault(key, []).append(d)
    labels = [c[0] for c in cands]
    res = {}
    for ((cell, rd), sess) in sorted(grp.items()):
        table = {lab: (st.mean(s[lab][0] for s in sess), sum(s[lab][1] for s in sess), sum(s[lab][2] for s in sess))
                 for lab in sess[0]}
        scores = score_round(table, n=len(table))
        elig_riv = [(v, lab) for lab, v in table.items() if lab not in labels and round(v[0], 2) > 0]
        for lab in labels:
            res.setdefault(cell, {}).setdefault(lab, []).append({
                **scores[lab], "avg_pnl": table[lab][0], "orders": table[lab][2] / len(sess),
                "notional": table[lab][1] / len(sess), "stopped": sum(s[lab][3] for s in sess),
                "pen": st.mean(s[lab][4] for s in sess),
                "riv_pnl": max((v[0] for v, _ in elig_riv), default=0.0),
                "riv_vol": max((v[1] for v, _ in elig_riv if v[2] >= 1), default=0.0) / len(sess),
                "riv_ord": max((v[2] for v, _ in elig_riv), default=0) / len(sess)})
    return res


def summarise(rs):
    m = lambda k: st.mean(r[k] for r in rs)
    rk = lambda k: st.mean(r[k] for r in rs if r[k] is not None) if any(r[k] is not None for r in rs) else None
    return {"total": m("total"), "min": min(r["total"] for r in rs), "sd": st.pstdev([r["total"] for r in rs]) if len(rs) > 1 else 0.0,
            "pnl": m("pnl"), "vol": m("vol"), "ord": m("ord"), "avg_pnl": m("avg_pnl"), "orders": m("orders"),
            "notional": m("notional"), "rk_vol": rk("rk_vol"), "rk_ord": rk("rk_ord"), "rk_pnl": rk("rk_pnl"),
            "elig": 100 * st.mean(1.0 if r["eligible"] else 0.0 for r in rs), "stopped": sum(r["stopped"] for r in rs),
            "pen": m("pen"), "riv_vol": m("riv_vol"), "riv_ord": m("riv_ord"), "riv_pnl": m("riv_pnl")}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--pop", default="competitive", help=f"comma list from {POPULATIONS} or 'all'")
    ap.add_argument("--source", default="synth", help="synth, replay or synth,replay")
    ap.add_argument("--limits", default="abs", help="customer hidden-limit mode: abs (price units, as r4_exchange.py), vol, or abs,vol")
    ap.add_argument("--customers", default="default", help=f"one of {tuple(S.CUSTOMERS)} (synth only)")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--sessions", type=int, default=30, help="sessions per simulated round")
    ap.add_argument("--intervals", type=int, default=S.INTERVALS)
    ap.add_argument("--income", type=float, default=INCOME, help="scale of the rivals' unsimulated side-book PnL per session")
    ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--dump", default="")
    a = ap.parse_args()
    pops = POPULATIONS if a.pop == "all" else tuple(a.pop.split(","))
    cands = [parse_bot(b) for b in a.bots]
    if len({c[0] for c in cands}) != len(cands):
        raise SystemExit("duplicate bot labels")
    last = [0]

    def prog(d, t):
        if d - last[0] >= max(1, t // 20):
            last[0] = d
            print(f"\r  {d}/{t} sessions", end="", flush=True, file=sys.stderr)
    res = evaluate(cands, pops, tuple(a.source.split(",")), tuple(a.limits.split(",")), a.customers, a.rounds, a.sessions,
                   a.seed0, a.jobs, a.intervals, prog, a.income)
    print(file=sys.stderr)
    print(f"{len(cands)} candidate(s) + {N_TEAMS - len(cands)} rivals; {a.rounds} rounds x {a.sessions} sessions x {a.intervals} intervals; "
          f"customers={a.customers}; points per round (max 2000)")
    f = lambda x: f"{x:.0f}" if x is not None else "-"
    for cell, d in res.items():
        print(f"\n[pop {cell[0]} | {cell[1]} | limits {cell[2]}]")
        w = max(34, max(len(cl) for cl in d) + 1)
        print(f"{'bot':<{w}}{'POINTS':>7}{'sd':>6}{'min':>6}{'pnl':>6}{'vol':>6}{'ord':>6}{'avgPnL':>9}{'orders':>8}{'rkP':>5}{'rkV':>5}"
              f"{'rkO':>5}{'elig%':>6}   best eligible rival: orders / notional per session")
        for cl, rs in sorted(d.items(), key=lambda kv: -summarise(kv[1])["total"]):
            o = summarise(rs)
            print(f"{cl:<{w}}{o['total']:>7.0f}{o['sd']:>6.0f}{o['min']:>6.0f}{o['pnl']:>6.0f}{o['vol']:>6.0f}{o['ord']:>6.0f}"
                  f"{o['avg_pnl']:>9.1f}{o['orders']:>8.1f}{f(o['rk_pnl']):>5}{f(o['rk_vol']):>5}{f(o['rk_ord']):>5}{o['elig']:>6.0f}"
                  f"   {o['riv_ord']:.0f} / {o['riv_vol']:.0f}   (ours {o['notional']:.0f})")
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        json.dump({"|".join(k): v for k, v in res.items()}, open(a.dump, "w"), default=str)


if __name__ == "__main__":
    main()
