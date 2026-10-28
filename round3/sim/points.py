"""Round 3 competition points: plays a candidate as one of N=40 teams against 39 rival bots in shared sessions.

Scoring (problem statement): each ranking gives ((N - r) / N)^2 x weight, dense ranking; round points P = 1000 for Round 3.
    net PnL         weight P     teams with a positive average PnL over the sessions, by that average
    customer volume weight P/2   those teams with >= 1 customer trade, by customer notional summed over the sessions
    customer orders weight P/2   the same teams, by RFQs filled summed over the sessions
Zero or negative average PnL = nothing from any ranking. Max 2,000.

Rival populations (39 RivalDealer bots, seeded): see population(). The informed ids are the same in every session, so a
rival population can be 'aware' (some rivals quote the informed ids wide).

    python round3/sim/points.py BOT [BOT ...] --pop naive,competitive,aware --rounds 3 --sessions 100
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import random
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from round2.sim import points as pts  # noqa: E402
from round3.sim import r3sim as S  # noqa: E402
from round3.sim.run import parse_bot  # noqa: E402

pts.P = 1000.0           # round points for Round 3
N_TEAMS = 40
POPULATIONS = ("naive", "competitive", "aware", "sleepy", "hogwar", "trend", "volwar", "volwar_hard")


def population(name, n=N_TEAMS - 1, seed=0, arb_share=0.65):
    """n RivalDealer specs (label, class, params). arb_share of them also run the gap arb."""
    r = random.Random(f"{name}-{seed}")
    U = r.uniform
    inf = S.FITTED_INFORMED
    spec = []

    def add(k, **kw):
        for _ in range(k):
            spec.append({kk: (vv() if callable(vv) else vv) for kk, vv in kw.items()})
    if name == "naive":          # R1-like: a few loss-leaders through the mid, a tight crowd, many wide quoters
        add(6, ref="exchange", lo=lambda: U(-0.14, -0.05), hi=lambda: U(-0.04, 0.0))
        add(12, ref="exchange", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.04, 0.10), skew=lambda: U(0, 0.004))
        add(6, ref="formula", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.03, 0.08), skew=lambda: U(0, 0.004))
        add(15, ref="exchange", lo=lambda: U(0.08, 0.2), hi=lambda: U(0.2, 0.4))
    elif name == "competitive":   # everyone prices off the formula, tight, with skew
        add(14, ref="formula", lo=lambda: U(0.0, 0.015), hi=lambda: U(0.02, 0.05), skew=lambda: U(0.001, 0.006))
        add(12, ref="exchange", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.03, 0.08), skew=lambda: U(0.0, 0.004))
        add(8, ref="formula", lo=lambda: U(0.02, 0.05), hi=lambda: U(0.06, 0.12), skew=lambda: U(0.0, 0.004))
        add(5, ref="exchange", lo=lambda: U(0.08, 0.15), hi=lambda: U(0.2, 0.3))
    elif name == "aware":         # half the field has found the informed customers and quotes them wide
        add(12, ref="formula", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.03, 0.07), skew=lambda: U(0.001, 0.005),
            known=inf, known_extra=lambda: U(0.3, 1.0))
        add(8, ref="exchange", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.03, 0.08), known=inf, known_extra=lambda: U(0.3, 1.0))
        add(12, ref="exchange", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.03, 0.08), skew=lambda: U(0.0, 0.004))
        add(7, ref="exchange", lo=lambda: U(0.08, 0.2), hi=lambda: U(0.2, 0.4))
    elif name == "sleepy":
        add(10, ref="exchange", lo=lambda: U(0.05, 0.12), hi=lambda: U(0.15, 0.3))
        add(15, ref="exchange", lo=lambda: U(0.1, 0.2), hi=lambda: U(0.25, 0.5))
        add(14, ref="exchange", lo=lambda: U(0.02, 0.06), hi=lambda: U(0.08, 0.15))
    elif name == "hogwar":        # a volume war: loss-leaders everywhere
        add(18, ref="exchange", lo=lambda: U(-0.2, -0.05), hi=lambda: U(-0.05, 0.0))
        add(11, ref="formula", lo=lambda: U(-0.02, 0.01), hi=lambda: U(0.02, 0.05), skew=lambda: U(0.0, 0.004))
        add(10, ref="exchange", lo=lambda: U(0.05, 0.1), hi=lambda: U(0.1, 0.25))
    elif name == "trend":         # competitive quoting, and a third of the field also runs a momentum book on A and B
        add(13, ref="formula", lo=lambda: U(0.0, 0.015), hi=lambda: U(0.02, 0.05), skew=lambda: U(0.001, 0.006),
            trend_hl=lambda: U(10, 40), trend_book=lambda: r.choice([25, 50, 75, 100]), trend_sat=lambda: U(0.1, 0.4))
        add(4, ref="formula", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.03, 0.07), known=inf, known_extra=lambda: U(0.3, 1.0))
        add(12, ref="exchange", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.03, 0.08), skew=lambda: U(0.0, 0.004))
        add(4, ref="exchange", lo=lambda: U(-0.1, -0.03), hi=lambda: U(-0.03, 0.0))
        add(6, ref="exchange", lo=lambda: U(0.08, 0.15), hi=lambda: U(0.2, 0.3))
    elif name in ("volwar", "volwar_hard"):
        # Volume-focused teams that stay eligible: they pay a fixed bonus per order (Round 1's pattern) and fund it with the
        # gap arb and, for some, a trend book. "hard": bigger bonuses and every volume team has a strong trend book
        hard = name == "volwar_hard"
        add(12, ref="formula" if hard else "exchange", lo=lambda: U(-0.01, 0.01), hi=lambda: U(0.01, 0.03),
            order_bonus=lambda: U(0.1, 0.8) if hard else U(0.05, 0.4),
            trend_hl=lambda: U(10, 30), trend_book=lambda: r.choice([75, 100] if hard else [0, 0, 50, 100]),
            trend_sat=lambda: U(0.03, 0.1) if hard else U(0.1, 0.4), arb_thr=lambda: U(0.05, 0.12), arb_size=20)
        add(10, ref="formula", lo=lambda: U(0.0, 0.015), hi=lambda: U(0.02, 0.05), skew=lambda: U(0.001, 0.006),
            trend_hl=lambda: U(10, 40), trend_book=lambda: r.choice([25, 50, 75, 100]), trend_sat=lambda: U(0.05, 0.3))
        add(10, ref="exchange", lo=lambda: U(0.0, 0.02), hi=lambda: U(0.03, 0.08), skew=lambda: U(0.0, 0.004))
        add(7, ref="exchange", lo=lambda: U(0.08, 0.15), hi=lambda: U(0.2, 0.3))
    else:
        raise ValueError(f"unknown population {name!r}")
    spec = (spec * 2)[:n]
    for kw in spec:                  # most teams also harvest the C vs A + B gap, as everyone did in Round 1
        if r.random() < arb_share:
            kw["arb_thr"], kw["arb_size"] = U(0.05, 0.14), r.choice([5, 10, 15, 20, 25])
    return [(f"r{i + 1:02d}", S.RivalDealer, {**kw, "seed": r.randrange(10 ** 6)}) for i, kw in enumerate(spec)]


def _session(args):
    cand, pop, kw = args
    res = S.run_session([cand] + pop, field="none", **kw)
    return {lab: (d["pnl"], d["cust_notional"], d["cust_trades"], d["stopped"], d["penalties"], d["edge_fair"], d["informed_pnl"])
            for lab, d in res["dealers"].items()}


def evaluate(candidates, pops=("competitive",), rounds=3, sessions=100, seed0=1, jobs=0, customers="fit", source="synth",
             progress=None, **kw):
    """candidates [(label, path, params)] -> {pop: {label: {mean points, components, per-round totals...}}}."""
    jobs = jobs or max(1, (os.cpu_count() or 2) - 1)
    tasks, meta = [], []
    for pname in pops:
        pop = population(pname)
        for cand in candidates:
            for k in range(rounds * sessions):
                seed = seed0 + k
                t = dict(seed=seed, customers=customers, source=source, **kw)
                if source == "replay":
                    t["start_row"] = (seed * 97) % (3000 - S.SETTLE_ROW - 2)
                tasks.append((cand, pop, t)); meta.append((pname, cand[0], k // sessions))
    results = []
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        for r in ex.map(_session, tasks, chunksize=2):
            results.append(r)
            if progress and len(results) % 10 == 0:
                progress(len(results), len(tasks))
    grp = {}
    for key, dealers in zip(meta, results):
        grp.setdefault(key, []).append(dealers)
    out = {}
    for (pname, cl, rd), sess in sorted(grp.items()):
        table = {lab: (st.mean(s[lab][0] for s in sess), sum(s[lab][1] for s in sess), sum(s[lab][2] for s in sess))
                 for lab in sess[0]}
        sc = pts.score_round(table, n=len(table))[cl]
        riv = [v for lab, v in table.items() if lab != cl and round(v[0], 2) > 0]
        o = out.setdefault(pname, {}).setdefault(cl, {"rounds": []})
        o["rounds"].append({**sc, "riv_pnl": max((v[0] for v in riv), default=0.0),
                            "riv_vol": max((v[1] for v in riv if v[2] >= 1), default=0.0),
                            "riv_ord": max((v[2] for v in riv), default=0), "avg_pnl": table[cl][0], "notional": table[cl][1], "orders": table[cl][2],
                            "stopped": sum(1 for s in sess if s[cl][3]), "penalties": st.mean(s[cl][4] for s in sess),
                            "edge": st.mean(s[cl][5] for s in sess), "informed": st.mean(s[cl][6] for s in sess)})
    for d in out.values():
        for o in d.values():
            rs = o["rounds"]
            for k in ("pnl", "vol", "ord", "total", "avg_pnl", "notional", "orders", "edge", "penalties", "informed",
                      "riv_pnl", "riv_vol", "riv_ord"):
                o[k] = st.mean(r[k] for r in rs)
            o["total_sd"] = st.pstdev([r["total"] for r in rs]) if len(rs) > 1 else 0.0
            o["total_min"] = min(r["total"] for r in rs)
            o["eligible_pct"] = 100 * sum(r["eligible"] for r in rs) / len(rs)
            o["rk"] = {k: (st.mean(r[k] for r in rs if r[k] is not None) if any(r[k] is not None for r in rs) else None)
                       for k in ("rk_pnl", "rk_vol", "rk_ord")}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--pop", default="competitive", help=f"comma list from {POPULATIONS} or 'all'")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--sessions", type=int, default=100, help="sessions per simulated round (the real round has 500)")
    ap.add_argument("--customers", default="fit", help=f"one of {tuple(S.CUSTOMERS)}")
    ap.add_argument("--source", default="synth")
    ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--dump", default="")
    a = ap.parse_args()
    pops = POPULATIONS if a.pop == "all" else tuple(a.pop.split(","))
    bots = [parse_bot(b) for b in a.bots]
    last = [0]

    def prog(d, t):
        if d - last[0] >= max(1, t // 20):
            last[0] = d
            print(f"\r  {d}/{t} sessions", end="", flush=True, file=sys.stderr)
    res = evaluate(bots, pops, a.rounds, a.sessions, a.seed0, a.jobs, a.customers, a.source, prog)
    print(file=sys.stderr)
    print(f"{a.rounds} rounds x {a.sessions} sessions; {N_TEAMS} teams; customers={a.customers}; points per round, max 2000")
    for pname in pops:
        print(f"\n[population {pname}]")
        w = max(34, max(len(cl) for cl in res[pname]) + 1)
        print(f"{'bot':<{w}}{'POINTS':>7}{'sd':>7}{'min':>7}{'pnl':>7}{'vol':>7}{'ord':>7}{'avgPnL':>8}{'orders':>8}"
              f"{'informed':>9}{'rkP':>5}{'rkV':>5}{'rkO':>5}{'elig%':>6}  best eligible rival: pnl / notional / orders")
        for cl, o in sorted(res[pname].items(), key=lambda kv: -kv[1]["total"]):
            rk = o["rk"]
            f = lambda x: f"{x:.0f}" if x is not None else "-"
            print(f"{cl:<{w}}{o['total']:>7.0f}{o['total_sd']:>7.0f}{o['total_min']:>7.0f}{o['pnl']:>7.0f}{o['vol']:>7.0f}"
                  f"{o['ord']:>7.0f}{o['avg_pnl']:>8.1f}{o['orders']:>8.0f}{o['informed']:>9.1f}{f(rk['rk_pnl']):>5}"
                  f"{f(rk['rk_vol']):>5}{f(rk['rk_ord']):>5}{o['eligible_pct']:>6.0f}"
                  f"  {o['riv_pnl']:.1f} / {o['riv_vol'] / 1e6:.2f}M / {o['riv_ord']:.0f}  (ours {o['notional'] / 1e6:.2f}M)")
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        json.dump(res, open(a.dump, "w"))


if __name__ == "__main__":
    main()
