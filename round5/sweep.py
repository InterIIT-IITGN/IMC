"""Solo parameter sweep in the R5 sim: one bot (several parameter sets) against a rival population, paired seeds.

    python round5/sweep.py BOT '{"risk": 1e-6}' '{"risk": 3e-7}' ... [--sessions 24] [--pop competitive] [--intervals 10]

In this sim the exchange has unlimited liquidity and no price impact, so the gap book's PnL ("book") does not depend on the
rivals; customer PnL ("cust", edge vs fair at fill time) and notional do. Prints mean per session (se in brackets).
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")


def one(args):
    from round5.sim import r5sim as S, points as P
    bot, params, seed, pop, intervals, source = args
    kw = dict(seed=seed, source=source, limit_mode="abs", customers="default", intervals=intervals)
    if source == "replay":
        kw["start_row"] = 2401 + (seed * 37) % 300 // 10 * 10
    res = S.run_session([("me", bot, params)] + P.population(pop, n=22), **kw)
    d = res["dealers"]["me"]
    return {"pnl": d["pnl"], "book": d["exch_pnl"], "cust": d["edge_fair"], "inv": d["inventory"], "notional": d["cust_notional"],
            "orders": d["cust_trades"], "pen": d["penalties"], "stopped": bool(d["stopped"])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bot")
    ap.add_argument("params", nargs="*")
    ap.add_argument("--sessions", type=int, default=24)
    ap.add_argument("--pop", default="competitive")
    ap.add_argument("--intervals", type=int, default=10)
    ap.add_argument("--source", default="synth")
    ap.add_argument("--seed0", type=int, default=9000)
    a = ap.parse_args()
    variants = [json.loads(p) for p in (a.params or ["{}"])]
    tasks = [(a.bot, v, a.seed0 + s, a.pop, a.intervals, a.source) for v in variants for s in range(a.sessions)]
    with ProcessPoolExecutor(max_workers=max(1, (os.cpu_count() or 2) - 2)) as ex:
        res = list(ex.map(one, tasks))
    print(f"{Path(a.bot).stem}: {a.sessions} sessions x {a.intervals} intervals, pop {a.pop}, {a.source}")
    print(f"{'params':<58}{'PnL':>16}{'book':>9}{'cust':>8}{'inv':>8}{'notional':>12}{'orders':>7}{'pen':>6}{'stop':>5}")
    for k, v in enumerate(variants):
        r = res[k * a.sessions:(k + 1) * a.sessions]
        m = lambda f: st.mean(x[f] for x in r)
        se = st.stdev(x["pnl"] for x in r) / len(r) ** .5
        print(f"{json.dumps(v)[:58]:<58}{m('pnl'):>9.0f} ({se:>4.0f}){m('book'):>9.0f}{m('cust'):>8.0f}{m('inv'):>8.0f}"
              f"{m('notional'):>12,.0f}{m('orders'):>7.0f}{m('pen'):>6.0f}{sum(x['stopped'] for x in r):>5}")


if __name__ == "__main__":
    main()
