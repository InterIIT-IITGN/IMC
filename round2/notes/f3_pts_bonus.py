"""F3 evaluator: points of candidates against the rival populations, with and without an arb cushion.

The +28 per-session cushion (what a capacity-aware gap arb earns; hyb_05_pure_arb makes ~28, sd 9) is added to the
candidate's session PnL before the round is scored; rivals are untouched. Both scores come from the SAME sessions.

    python round2/notes/f3_pts_bonus.py BOT[:{json}] ... --pop r1like,competitive --rounds 3 --sessions 20 --jobs 3 [--bonus 28]
"""
import argparse, json, os, statistics as st, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round2.sim import points as _pts  # noqa: E402
from round2.sim.points import _session, score_round, parse_bot, _p  # noqa: E402
import random  # noqa: E402


def population(name):
    """points.population plus two harsher populations of ours (22 rivals each, seeded)."""
    if name not in ("arbheavy", "tightmm"):
        return _pts.population(name)
    r = random.Random(f"f3-{name}")
    U = r.uniform
    bots = []
    if name == "arbheavy":      # most of the field harvests the exchange gaps; PnL ranks are decided by arb quality
        bots += [_p("op_gap_arb", c_size=r.choice([10, 15, 25]), d_size=r.choice([10, 15, 25]), e_size=r.choice([8, 10, 20]),
                    threshold=U(0.02, 0.08), quote_edge=U(0.2, 0.6)) for _ in range(12)]
        bots += [_p("op_mid_fixed", edge=U(0.04, 0.10), seed=r.randrange(10**6)) for _ in range(4)]
        bots += [_p("op_learner", prior_edge=U(0.04, 0.09)) for _ in range(3)]
        bots += [_p("op_wide_passive", edge=U(0.15, 0.3)) for _ in range(3)]
    else:                       # everyone tight and rational: a customer-flow price war without loss-leaders
        bots += [_p("op_formula_tight", edge=U(0.0, 0.025)) for _ in range(6)]
        bots += [_p("op_learner", prior_edge=U(0.02, 0.05), min_edge=U(0.0, 0.01)) for _ in range(6)]
        bots += [_p("op_skew_mm", edge=U(0.01, 0.03)) for _ in range(4)]
        bots += [_p("op_mid_fixed", edge=U(0.01, 0.03), seed=r.randrange(10**6)) for _ in range(4)]
        bots += [_p("op_gap_arb", threshold=U(0.03, 0.07)) for _ in range(2)]
    return [(f"r{i + 1:02d}_{b[0][3:]}", b[1], b[2]) for i, b in enumerate(bots)]


def evaluate_bonus(cands, pops, rounds, sessions, seed0=1, jobs=3, bonus=28.0, toxic=None, intervals=20, rfqs=50):
    kw = dict(intervals=intervals, rfqs=rfqs, limit_offset=(0.03, 0.30), toxic=toxic, source="synth")
    tasks, meta = [], []
    for pn in pops:
        pop = population(pn)
        for c in cands:
            for k in range(rounds * sessions):
                tasks.append((c, pop, seed0 + k, dict(kw))); meta.append((pn, c[0], k // sessions))
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        res = list(ex.map(_session, tasks, chunksize=2))
    grp = {}
    for (pn, cl, rd), (seed, dealers) in zip(meta, res):
        grp.setdefault((pn, cl, rd), []).append(dealers)
    out = {}
    for (pn, cl, rd), sess in sorted(grp.items()):
        labels = list(sess[0])
        base = {l: (st.mean(s[l][0] for s in sess), sum(s[l][1] for s in sess), sum(s[l][2] for s in sess)) for l in labels}
        for tag, b in (("raw", 0.0), ("cushion", bonus)):
            t = dict(base)
            t[cl] = (base[cl][0] + b, base[cl][1], base[cl][2])
            me = score_round(t, n=len(labels))[cl]
            o = out.setdefault(pn, {}).setdefault(cl, {}).setdefault(tag, [])
            o.append({**me, "avg_pnl": t[cl][0], "notional": t[cl][1], "orders": t[cl][2]})
    summ = {}
    for pn, d in out.items():
        for cl, tags in d.items():
            r = {}
            for tag, rs in tags.items():
                m = lambda k: st.mean(x[k] for x in rs)
                rk = lambda k: (st.mean(x[k] for x in rs if x[k] is not None) if any(x[k] is not None for x in rs) else None)
                r[tag] = {"total": m("total"), "sd": st.pstdev([x["total"] for x in rs]) if len(rs) > 1 else 0.0,
                          "pnl": m("pnl"), "vol": m("vol"), "ord": m("ord"), "avg_pnl": m("avg_pnl"),
                          "orders": m("orders"), "notional": m("notional"), "elig": 100 * sum(x["eligible"] for x in rs) / len(rs),
                          "rkP": rk("rk_pnl"), "rkV": rk("rk_vol"), "rkO": rk("rk_ord")}
            r["_rounds_cushion"] = [x["total"] for x in tags["cushion"]]
            r["_rounds_raw"] = [x["total"] for x in tags["raw"]]
            summ.setdefault(pn, {})[cl] = r
    return summ


def table(summ, pops, order_by="cushion", first=None):
    f = lambda x: "-" if x is None else f"{x:.0f}"
    for pn in pops:
        base = summ[pn].get(first) if first else None
        print(f"\n[{pn}]  points raw | with cushion (pnl/vol/ord split) | avgPnL | orders | notional | ranks P/V/O (raw) | elig%")
        for cl, r in sorted(summ[pn].items(), key=lambda kv: -kv[1][order_by]["total"]):
            a, b = r["raw"], r["cushion"]
            extra = ""
            if base is not None and cl != first:
                d = [x - y for x, y in zip(r["_rounds_cushion"], base["_rounds_cushion"])]
                n = len(d); m = sum(d) / n
                se = (sum((x - m) ** 2 for x in d) / max(1, n - 1)) ** 0.5 / n ** 0.5
                extra = f"  paired vs first: {m:+.1f} +- {se:.1f}"
            print(f"{cl[:46]:<46} {a['total']:6.1f} | {b['total']:6.1f} ({b['pnl']:4.1f}/{b['vol']:4.1f}/{b['ord']:4.1f}) | "
                  f"{a['avg_pnl']:7.1f} | {a['orders']:6.0f} | {a['notional']/1000:7.0f}k | {f(a['rkP'])}/{f(a['rkV'])}/{f(a['rkO'])} | {a['elig']:.0f}{extra}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bots", nargs="+"); ap.add_argument("--pop", default="r1like,competitive")
    ap.add_argument("--rounds", type=int, default=3); ap.add_argument("--sessions", type=int, default=20)
    ap.add_argument("--jobs", type=int, default=3); ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--bonus", type=float, default=28.0); ap.add_argument("--dump", default="")
    a = ap.parse_args()
    pops = tuple(a.pop.split(",")) if a.pop != "all" else ("competitive", "arbheavy", "tightmm", "hogwar")
    cands = [parse_bot(b) for b in a.bots]
    summ = evaluate_bonus(cands, pops, a.rounds, a.sessions, a.seed0, a.jobs, a.bonus)
    table(summ, pops, first=cands[0][0])
    if a.dump:
        json.dump(summ, open(a.dump, "w"))


if __name__ == "__main__":
    main()
