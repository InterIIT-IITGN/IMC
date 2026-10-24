"""F2 wrapper around round2/sim/points.py: score the same sessions with and without an arb cushion.

    python round2/notes/f2_aggr_points.py BOT[:{params}] ... --pop r1like,competitive --rounds 3 --sessions 20 --jobs 3 --bonus 28

For every (bot, population) the sessions are played ONCE (23 teams, rivals = points.population(name)); every simulated
round is then scored with the real formula twice: as played, and with `--bonus` added to our per-session PnL
(the ~+28/session of gap arb that F1 adds later; rivals are unchanged). Also prints the per-session PnL sd and the
implied probability that the 100-session average is <= 0 (normal approximation, no cushion and with cushion).
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import math
import os
from pathlib import Path
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round2.sim import points as pts  # noqa: E402


def phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def run(cands, pops, rounds, sessions, seed0=1, jobs=3, bonus=28.0, toxic=None, source="synth", progress=None,
        boot=0, round_size=100):
    kw = dict(intervals=20, rfqs=50, limit_offset=(0.03, 0.30), toxic=toxic, source=source)
    tasks, meta = [], []
    for pname in pops:
        pop = pts.population(pname)
        for cand in cands:
            for k in range(rounds * sessions):
                seed = seed0 + k
                kws = dict(kw)
                if source == "replay":
                    kws["start_row"] = (seed * 97) % 996
                tasks.append((cand, pop, seed, kws))
                meta.append((pname, cand[0], k // sessions))
    res = []
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        for i, r in enumerate(ex.map(pts._session, tasks, chunksize=2)):
            res.append(r)
            if progress and (i + 1) % max(1, len(tasks) // 10) == 0:
                progress(i + 1, len(tasks))
    grp = {}
    for (pname, cl, rd), (seed, dealers) in zip(meta, res):
        grp.setdefault((pname, cl, rd), []).append(dealers)
    if boot:
        return _bootstrap(grp, bonus, boot, round_size)
    out = {}
    for (pname, cl, rd), sess in sorted(grp.items()):
        labels = list(sess[0])
        for b in (0.0, bonus):
            table = {}
            for lab in labels:
                pn = [s[lab][0] + (b if lab == cl else 0.0) for s in sess]
                table[lab] = (sum(pn) / len(pn), sum(s[lab][1] for s in sess), sum(s[lab][2] for s in sess))
            sc = pts.score_round(table, n=len(labels))[cl]
            o = out.setdefault((pname, cl, b), {"rounds": [], "pnl_sessions": []})
            o["rounds"].append({**sc, "avg_pnl": table[cl][0], "orders": table[cl][2], "notional": table[cl][1]})
            if b == 0.0:
                o["pnl_sessions"] += [s[cl][0] for s in sess]
    summ = {}
    for (pname, cl, b), o in out.items():
        rs = o["rounds"]
        s = {k: st.mean(r[k] for r in rs) for k in ("total", "pnl", "vol", "ord", "avg_pnl", "orders", "notional")}
        s["total_sd"] = st.pstdev([r["total"] for r in rs]) if len(rs) > 1 else 0.0
        s["total_se"] = s["total_sd"] / math.sqrt(len(rs))
        s["elig"] = 100 * sum(r["eligible"] for r in rs) / len(rs)
        ps = out[(pname, cl, 0.0)]["pnl_sessions"]
        m, sd = st.mean(ps) + b, st.pstdev(ps)
        s["sess_mean"], s["sess_sd"] = m, sd
        s["p_neg100"] = 100 * phi(-m / (sd / 10.0)) if sd > 0 else (0.0 if m > 0 else 100.0)
        s["rk"] = tuple(st.mean(r[k] for r in rs if r[k] is not None) if any(r[k] is not None for r in rs) else None
                        for k in ("rk_pnl", "rk_vol", "rk_ord"))
        summ[(pname, cl, b)] = s
    return summ


def _bootstrap(grp, bonus, boot, round_size):
    """Resample `boot` rounds of `round_size` sessions (with replacement, jointly over all 23 teams) from the pooled sessions."""
    import random
    pooled = {}
    for (pname, cl, rd), sess in grp.items():
        pooled.setdefault((pname, cl), []).extend(sess)
    summ = {}
    for (pname, cl), sess in sorted(pooled.items()):
        rng = random.Random(pname)          # same draws for every setting: paired comparison
        labels = list(sess[0])
        rows = {0.0: [], bonus: []}
        for _ in range(boot):
            idx = [rng.randrange(len(sess)) for _ in range(round_size)]
            for b in (0.0, bonus):
                table = {}
                for lab in labels:
                    pn = [sess[i][lab][0] + (b if lab == cl else 0.0) for i in idx]
                    table[lab] = (sum(pn) / len(pn), sum(sess[i][lab][1] for i in idx), sum(sess[i][lab][2] for i in idx))
                sc = pts.score_round(table, n=len(labels))[cl]
                rows[b].append({**sc, "avg_pnl": table[cl][0], "orders": table[cl][2], "notional": table[cl][1]})
        ps = [x[cl][0] for x in sess]
        for b in (0.0, bonus):
            rs = rows[b]
            s = {k: st.mean(r[k] for r in rs) for k in ("total", "pnl", "vol", "ord", "avg_pnl", "orders", "notional")}
            s["total_sd"] = st.pstdev([r["total"] for r in rs])
            s["total_se"] = s["total_sd"]      # in bootstrap mode this is the sd of ONE round's points
            s["elig"] = 100 * sum(r["eligible"] for r in rs) / len(rs)
            m, sd = st.mean(ps) + b, st.pstdev(ps)
            s["sess_mean"], s["sess_sd"] = m, sd
            s["p_neg100"] = 100 * phi(-m / (sd / 10.0)) if sd > 0 else (0.0 if m > 0 else 100.0)
            s["rk"] = tuple(st.mean(r[k] for r in rs if r[k] is not None) if any(r[k] is not None for r in rs) else None
                            for k in ("rk_pnl", "rk_vol", "rk_ord"))
            summ[(pname, cl, b)] = s
    return summ


def parse_bot(spec):
    return pts.parse_bot(spec)


def table(summ, pops, cands, bonus):
    lines = []
    f = lambda x: f"{x:.0f}" if x is not None else "-"
    for pname in pops:
        lines.append(f"\n[population {pname}]   POINTS (se over rounds) as played | with +{bonus:g}/session arb cushion")
        lines.append(f"{'bot':<46}{'PTS':>6}{'sdR':>5}{'pnl':>5}{'vol':>5}{'ord':>5}{'avgPnL':>8}{'sdS':>6}{'P(<=0)%':>8}{'elig%':>6}{'ordN':>7}{'rkP/V/O':>9} |"
                     f"{'PTS+':>6}{'sdR':>5}{'pnl':>5}{'vol':>5}{'ord':>5}{'elig%':>6}")
        rows = []
        for c in cands:
            a, b = summ[(pname, c[0], 0.0)], summ[(pname, c[0], bonus)]
            rows.append((c[0], a, b))
        for lab, a, b in sorted(rows, key=lambda r: -r[1]["total"]):
            rk = a["rk"]
            lines.append(f"{lab[:46]:<46}{a['total']:>6.1f}{a['total_se']:>5.1f}{a['pnl']:>5.0f}{a['vol']:>5.0f}{a['ord']:>5.0f}{a['avg_pnl']:>8.1f}"
                         f"{a['sess_sd']:>6.0f}{a['p_neg100']:>8.1f}{a['elig']:>6.0f}{a['orders']:>7.0f}{f(rk[0])+'/'+f(rk[1])+'/'+f(rk[2]):>9} |"
                         f"{b['total']:>6.1f}{b['total_se']:>5.1f}{b['pnl']:>5.0f}{b['vol']:>5.0f}{b['ord']:>5.0f}{b['elig']:>6.0f}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--pop", default="r1like,competitive,hogwar,sleepy")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--sessions", type=int, default=20)
    ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--bonus", type=float, default=28.0)
    ap.add_argument("--toxic", default="")
    ap.add_argument("--source", default="synth")
    ap.add_argument("--boot", type=int, default=0, help="bootstrap this many 100-session rounds from the pooled sessions (use rounds=1, sessions=N)")
    ap.add_argument("--round-size", type=int, default=100)
    ap.add_argument("--dump", default="")
    a = ap.parse_args()
    pops = pts.POPULATIONS if a.pop == "all" else tuple(a.pop.split(","))
    toxic = None
    if a.toxic:
        from round2.sim.run import TOXIC
        toxic = TOXIC[a.toxic]
    cands = [parse_bot(b) for b in a.bots]

    def prog(d, t):
        print(f"\r  {d}/{t} sessions", end="", file=sys.stderr, flush=True)
    summ = run(cands, pops, a.rounds, a.sessions, a.seed0, a.jobs, a.bonus, toxic, a.source, prog, a.boot, a.round_size)
    print(file=sys.stderr)
    print(f"{a.rounds} rounds x {a.sessions} sessions, 23 teams, seed0 {a.seed0}, customers {a.toxic or 'clean'}")
    print(table(summ, pops, cands, a.bonus))
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        json.dump({f"{k[0]}|{k[1]}|{k[2]}": {kk: vv for kk, vv in v.items()} for k, v in summ.items()}, open(a.dump, "w"))


if __name__ == "__main__":
    main()
