"""Parameter sweep with risk metrics: mean, sd, 5th percentile, share of losing sessions, limit utilisation.

    python round2/sim/sweep.py round2/strategies/kalp_r2_v4.py --grid '{"gamma": [0, 2e-5, 5e-5], "factor_mode": ["two", "one"]}'
    python round2/sim/sweep.py BOT --variants '[{}, {"gamma": 5e-5}]' --field medium,tight --sessions 100

Every variant plays the same sessions (paired). Sorted by the score column: mean - risk x sd
(--risk, default 0.5), a simple stand-in for "high PnL, few losing sessions".
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import itertools
import json
import os
from pathlib import Path
import statistics as st
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from round2.sim.r2sim import SESSION_END_LIMITS, run_session  # noqa: E402
from round2.sim.run import TOXIC  # noqa: E402

INTERVAL = {k: 2 * v for k, v in SESSION_END_LIMITS.items()}


def _one(args):
    bot, params, kw = args
    r = run_session([("x", bot, params)], **kw)
    d = r["dealers"]["x"]
    util = st.mean(d["max_abs_pos"][k] / INTERVAL[k] for k in "ABCDE")
    return {"pnl": d["pnl"], "edge": d["edge_fair"], "inv": d["inventory"], "pen": d["penalties"],
            "exch": d["exch_units"], "units": d["cust_units"], "util": util, "stopped": bool(d["stopped"])}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bot")
    ap.add_argument("--grid", default="", help="JSON {param: [values]}; cartesian product")
    ap.add_argument("--variants", default="", help="JSON list of param dicts")
    ap.add_argument("--base", default="{}", help="JSON params applied to every variant")
    ap.add_argument("--field", default="medium")
    ap.add_argument("--toxic", default="clean")
    ap.add_argument("--source", default="synth")
    ap.add_argument("--sessions", type=int, default=80)
    ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--risk", type=float, default=0.5)
    ap.add_argument("--jobs", type=int, default=0)
    a = ap.parse_args()

    base = json.loads(a.base)
    if a.grid:
        g = json.loads(a.grid)
        keys = list(g)
        variants = [dict(zip(keys, vals)) for vals in itertools.product(*(g[k] for k in keys))]
    elif a.variants:
        variants = json.loads(a.variants)
    else:
        variants = [{}]
    bot = str(Path(a.bot).resolve())
    scen = [(f, t) for f in a.field.split(",") for t in a.toxic.split(";")]
    tasks, keys = [], []
    for vi, v in enumerate(variants):
        for f, t in scen:
            for i in range(a.sessions):
                seed = a.seed0 + i
                kw = dict(seed=seed, source=a.source, start_row=(seed * 97) % 996 if a.source == "replay" else 0,
                          field=f, toxic=TOXIC[t])
                tasks.append((bot, {**base, **v}, kw)); keys.append((vi, f, t))
    jobs = a.jobs or max(1, (os.cpu_count() or 2) - 1)
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        res = list(ex.map(_one, tasks, chunksize=max(1, len(tasks) // (jobs * 4))))
    by = {}
    for k, r in zip(keys, res):
        by.setdefault(k, []).append(r)
    for f, t in scen:
        print(f"\n[field {f} | customers {t}] {a.sessions} sessions, score = mean - {a.risk} x sd")
        print(f"{'variant':<58}{'mean':>8}{'sd':>8}{'score':>8}{'p5':>8}{'lose%':>7}{'edge':>8}{'inv':>8}"
              f"{'pen':>6}{'units':>7}{'util':>6}")
        rows = []
        for vi, v in enumerate(variants):
            rs = by[(vi, f, t)]
            p = sorted(r["pnl"] for r in rs)
            m, sd = st.mean(p), st.pstdev(p)
            rows.append((m - a.risk * sd, json.dumps(v, separators=(",", ":")), m, sd, p[len(p) // 20],
                         100 * sum(x < 0 for x in p) / len(p), st.mean(r["edge"] for r in rs),
                         st.mean(r["inv"] for r in rs), st.mean(r["pen"] for r in rs),
                         st.mean(r["units"] for r in rs), st.mean(r["util"] for r in rs)))
        for sc, name, m, sd, p5, lose, e, inv, pen, u, util in sorted(rows, reverse=True):
            print(f"{name[:58]:<58}{m:>8.1f}{sd:>8.1f}{sc:>8.1f}{p5:>8.1f}{lose:>6.0f}%{e:>8.1f}{inv:>8.1f}"
                  f"{pen:>6.1f}{u:>7.0f}{util:>6.2f}")


if __name__ == "__main__":
    main()
