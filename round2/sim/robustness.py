"""Robustness test: run bots over many synthetic price scenarios x rival populations (paired seeds).

    python round2/sim/robustness.py round2/strategies/kalp_r2_v7.py round2/strategies/harsh_r2_v1.py
    python round2/sim/robustness.py A.py B.py --scenarios uncertain,stress --pops r1like,tightmm --sessions 300 --dump out/rob.json

Every bot plays the same seeds (so the same prices and RFQs) against the same 22 rivals, one bot at a time.
Reported per (scenario, population, bot): mean / sd / worst session PnL, share of sessions with PnL < 0,
the mean over simulated 100-session rounds (P(round average <= 0) = the points cliff), and expected points.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import statistics as st
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from round2.sim.points import parse_bot, population, score_round, _session  # noqa: E402

SOURCES = {"replay": "replay", "synth": "synth"}


def source_of(name):
    return name if name in SOURCES else f"synth:{name}"


def run(bots, scenarios, pops, sessions, seed0, jobs):
    tasks, meta = [], []
    for sc in scenarios:
        src = source_of(sc)
        for pn in pops:
            pop = population(pn)
            for b in bots:
                for k in range(sessions):
                    seed = seed0 + k
                    kw = dict(intervals=20, rfqs=50, limit_offset=(0.03, 0.30), toxic=None, source=src)
                    if src == "replay":
                        kw["start_row"] = (seed * 97) % 996
                    tasks.append((b, pop, seed, kw)); meta.append((sc, pn, b[0], seed))
    res = {}
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        for i, (m, (_, d)) in enumerate(zip(meta, ex.map(_session, tasks, chunksize=1))):
            res[m] = d
            if i % 50 == 0:
                print(f"\r  {i}/{len(tasks)}", end="", file=sys.stderr, flush=True)
    print(file=sys.stderr)
    return res


def summarise(res, bots, scenarios, pops, sessions, seed0, round_size):
    out = {}
    for sc in scenarios:
        for pn in pops:
            for b in bots:
                lab = b[0]
                pnl = [res[(sc, pn, lab, seed0 + k)][lab][0] for k in range(sessions)]
                stopped = sum(1 for k in range(sessions) if res[(sc, pn, lab, seed0 + k)][lab][3])
                rounds = []
                for r in range(sessions // round_size):
                    ks = range(r * round_size, (r + 1) * round_size)
                    table = {}
                    for l in res[(sc, pn, lab, seed0)]:
                        rows = [res[(sc, pn, lab, seed0 + k)][l] for k in ks]
                        table[l] = (sum(x[0] for x in rows) / len(rows), sum(x[1] for x in rows), sum(x[2] for x in rows))
                    s = score_round(table, n=len(table))[lab]
                    rounds.append((s["total"], table[lab][0], s["eligible"]))
                out[(sc, pn, lab)] = {
                    "mean": st.mean(pnl), "sd": st.pstdev(pnl), "worst": min(pnl), "lose%": 100 * sum(p < 0 for p in pnl) / len(pnl),
                    "pts": st.mean(r[0] for r in rounds) if rounds else float("nan"),
                    "pts_min": min((r[0] for r in rounds), default=float("nan")),
                    "round_avg_min": min((r[1] for r in rounds), default=float("nan")),
                    "elig%": 100 * sum(r[2] for r in rounds) / len(rounds) if rounds else float("nan"),
                    "stopped": stopped}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--scenarios", default="replay,base,uncertain,stress,calm")
    ap.add_argument("--pops", default="r1like,competitive,tightmm")
    ap.add_argument("--sessions", type=int, default=200, help="per (scenario, population, bot)")
    ap.add_argument("--round-size", type=int, default=50, help="sessions per simulated round for the points columns")
    ap.add_argument("--seed0", type=int, default=1000)
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--dump", default="")
    a = ap.parse_args()
    bots = [parse_bot(b) for b in a.bots]
    scenarios, pops = a.scenarios.split(","), a.pops.split(",")
    res = run(bots, scenarios, pops, a.sessions, a.seed0, a.jobs or max(1, (os.cpu_count() or 2) - 1))
    sm = summarise(res, bots, scenarios, pops, a.sessions, a.seed0, a.round_size)
    print(f"{a.sessions} sessions per cell, rounds of {a.round_size} sessions (points need 23 teams: bot + 22 rivals)")
    hdr = f"{'scenario':<10}{'pop':<12}{'bot':<20}{'mean':>8}{'sd':>7}{'worst':>8}{'lose%':>7}{'pts':>7}{'ptsMin':>8}{'rndAvgMin':>10}{'elig%':>7}{'stop':>5}"
    print(hdr)
    for sc in scenarios:
        for pn in pops:
            for b in bots:
                r = sm[(sc, pn, b[0])]
                print(f"{sc:<10}{pn:<12}{b[0][:19]:<20}{r['mean']:>8.1f}{r['sd']:>7.1f}{r['worst']:>8.0f}{r['lose%']:>7.1f}"
                      f"{r['pts']:>7.1f}{r['pts_min']:>8.1f}{r['round_avg_min']:>10.1f}{r['elig%']:>7.0f}{r['stopped']:>5}")
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        json.dump({"|".join(k): v for k, v in sm.items()}, open(a.dump, "w"), indent=1)


if __name__ == "__main__":
    main()
