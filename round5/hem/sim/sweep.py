"""Paired parameter sweep, bot alone (no rivals), same seeds for every variant. Reports PnL split and flow by customer type.

    python round5/hem/sim/sweep.py BOT '{"flow_weight":0}' '{"flow_weight":0.02}' --seeds 6 --intervals 100 --customers default
"""
import argparse
import json
from multiprocessing import Pool
from pathlib import Path
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from round5.hem.sim import r5sim as S  # noqa: E402


def one(args):
    bot, prm, seed, kw = args
    r = S.run_session([("bot", bot, prm)], seed=seed, **kw)
    d = r["dealers"]["bot"]
    bt = d.get("by_type", {})
    return dict(pnl=d["pnl"], orders=d["cust_trades"], notional=d["cust_notional"], edge=d.get("edge_fair", 0.0),
                exch=d.get("exch_pnl", 0.0), fees=d["fees"], pen=d["penalties"], stop=bool(d["stopped"]), maxms=d["max_call_ms"],
                smart=bt.get("smart", {}).get("held", 0.0), dumb=bt.get("dumb", {}).get("held", 0.0))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("bot")
    ap.add_argument("variants", nargs="+")
    ap.add_argument("--seeds", type=int, default=6)
    ap.add_argument("--seed0", type=int, default=500)
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--customers", default="default")
    ap.add_argument("--gap-mult", type=float, default=1.0)
    ap.add_argument("--vol-mult", type=float, default=1.0)
    ap.add_argument("--source", default="synth")
    ap.add_argument("--jobs", type=int, default=10)
    a = ap.parse_args()
    kw = dict(intervals=a.intervals, customers=a.customers, gap_mult=a.gap_mult, vol_mult=a.vol_mult, source=a.source)
    vs = [json.loads(v) for v in a.variants]
    seeds = list(range(a.seed0, a.seed0 + a.seeds))
    jobs = [(a.bot, v, s, kw) for v in vs for s in seeds]
    with Pool(a.jobs) as p:
        res = p.map(one, jobs)
    res = [res[i * len(seeds):(i + 1) * len(seeds)] for i in range(len(vs))]
    base = [r["pnl"] for r in res[0]]
    print(f"{a.bot}  {kw}  seeds {seeds[0]}..{seeds[-1]}")
    print(f"{'variant':42s} {'PnL':>9s} {'dPnL vs 1st':>14s} {'orders':>7s} {'notional':>11s} {'edge':>9s} {'exch':>9s} {'fees':>7s} {'pen':>6s} {'smart_held':>10s} {'dumb_held':>9s} stop maxms")
    for v, rs in zip(a.variants, res):
        pn = [r["pnl"] for r in rs]
        d = [x - y for x, y in zip(pn, base)]
        se = st.stdev(d) / len(d) ** .5 if len(d) > 1 and any(d) else 0.0
        m = lambda k: st.mean(r[k] for r in rs)
        print(f"{v:42s} {st.mean(pn):9.0f} {st.mean(d):+8.0f}±{se:<5.0f} {m('orders'):7.0f} {m('notional'):11.0f} {m('edge'):9.0f} {m('exch'):9.0f} "
              f"{m('fees'):7.0f} {m('pen'):6.0f} {m('smart'):10.0f} {m('dumb'):9.0f} {sum(r['stop'] for r in rs):4d} {max(r['maxms'] for r in rs):5.0f}")
