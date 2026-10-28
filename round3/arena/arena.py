"""Round 3 arena: every candidate in the SAME sessions (they compete for the RFQs), the rest of the 40 teams filled with
rivals from a round3/sim/points.py population, points scored over all 40 teams with the competition formula.

    python round3/arena/arena.py BOT [BOT ...] --pop competitive,trend --source synth,replay --rounds 2 --sessions 50
    python round3/arena/arena.py 'round3/arena/ports/sub_r1_3089_r3.py:{"r3_book": false}' ...

Bot specs as in round3/sim/run.py (path or path:{json params}). Labels must be unique; a repeated file gets its params in
the label. --customers applies to synth only (replay uses the real RFQs of r3_rfqs.csv, 20 per interval).
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from round2.sim import points as pts  # noqa: E402
from round3.sim import r3sim as S  # noqa: E402
from round3.sim.points import N_TEAMS, population  # noqa: E402
from round3.sim.run import parse_bot  # noqa: E402

pts.P = 1000.0


def _session(args):
    bots, kw = args
    res = S.run_session(bots, field="none", **kw)
    return {lab: (d["pnl"], d["cust_notional"], d["cust_trades"], bool(d["stopped"]), d["penalties"])
            for lab, d in res["dealers"].items()}


def run(cands, pops, sources, customers, rounds, sessions, seed0, jobs):
    tasks, meta = [], []
    for pname in pops:
        rivals = population(pname, n=N_TEAMS - len(cands))
        for src in sources:
            for k in range(rounds * sessions):
                seed = seed0 + k
                kw = dict(seed=seed, source=src, customers=customers)
                if src == "replay":
                    kw["start_row"] = (seed * 97) % (3000 - S.SETTLE_ROW - 2)
                tasks.append((cands + rivals, kw)); meta.append((pname, src, k // sessions))
    out = []
    with ProcessPoolExecutor(max_workers=jobs or max(1, (os.cpu_count() or 2) - 1)) as ex:
        for i, r in enumerate(ex.map(_session, tasks, chunksize=1), 1):
            out.append(r)
            if i % max(1, len(tasks) // 20) == 0:
                print(f"\r  {i}/{len(tasks)} sessions", end="", flush=True, file=sys.stderr)
    print(file=sys.stderr)
    grp = {}
    for key, d in zip(meta, out):
        grp.setdefault(key, []).append(d)
    labels = [c[0] for c in cands]
    res = {}
    for (pname, src, rd), sess in sorted(grp.items()):
        table = {lab: (st.mean(s[lab][0] for s in sess), sum(s[lab][1] for s in sess), sum(s[lab][2] for s in sess))
                 for lab in sess[0]}
        scores = pts.score_round(table, n=len(table))
        for lab in labels:
            o = res.setdefault((pname, src), {}).setdefault(lab, [])
            o.append({**scores[lab], "avg_pnl": table[lab][0], "orders": table[lab][2] / len(sess),
                      "notional": table[lab][1] / len(sess), "stopped": sum(s[lab][3] for s in sess),
                      "pen": st.mean(s[lab][4] for s in sess)})
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--pop", default="competitive,trend")
    ap.add_argument("--source", default="synth,replay")
    ap.add_argument("--customers", default="fit")
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--sessions", type=int, default=50)
    ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--dump", default="")
    a = ap.parse_args()
    cands = [parse_bot(b) for b in a.bots]
    if len({c[0] for c in cands}) != len(cands):
        raise SystemExit("duplicate bot labels")
    res = run(cands, a.pop.split(","), a.source.split(","), a.customers, a.rounds, a.sessions, a.seed0, a.jobs)
    total = {}
    print(f"{len(cands)} candidates + {N_TEAMS - len(cands)} rivals in shared sessions; {a.rounds} rounds x {a.sessions} "
          f"sessions; customers={a.customers}; points per round, max 2000")
    for (pname, src), d in res.items():
        print(f"\n[{pname} | {src}]")
        print(f"{'bot':<40}{'POINTS':>7}{'min':>6}{'pnl':>6}{'vol':>6}{'ord':>6}{'avgPnL':>8}{'orders':>8}{'notional':>10}"
              f"{'rkP':>5}{'rkV':>5}{'rkO':>5}{'elig%':>6}{'stop':>5}")
        rows = sorted(d.items(), key=lambda kv: -st.mean(r["total"] for r in kv[1]))
        for lab, rs in rows:
            m = lambda k: st.mean(r[k] for r in rs)
            rk = lambda k: (f"{st.mean(r[k] for r in rs if r[k] is not None):.0f}"
                            if any(r[k] is not None for r in rs) else "-")
            total.setdefault(lab, []).append(m("total"))
            print(f"{lab[:40]:<40}{m('total'):>7.0f}{min(r['total'] for r in rs):>6.0f}{m('pnl'):>6.0f}{m('vol'):>6.0f}"
                  f"{m('ord'):>6.0f}{m('avg_pnl'):>8.1f}{m('orders'):>8.0f}{m('notional'):>10.0f}{rk('rk_pnl'):>5}"
                  f"{rk('rk_vol'):>5}{rk('rk_ord'):>5}{100 * m('eligible'):>6.0f}{sum(r['stopped'] for r in rs):>5}")
    print("\n[overall: mean points over every population x source]")
    for lab, v in sorted(total.items(), key=lambda kv: -st.mean(kv[1])):
        print(f"{lab[:40]:<40}{st.mean(v):>7.0f}{min(v):>7.0f}")
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        json.dump({f"{p}|{s}": d for (p, s), d in res.items()}, open(a.dump, "w"), default=str)


if __name__ == "__main__":
    main()
