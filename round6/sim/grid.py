"""Parameter sweeps on identical sessions.

    python -m round6.sim.grid BOT --grid '{"w_alpha":[0.5,1],"edge_bps":[0,2]}' --sessions 48 --intervals 200
    python -m round6.sim.grid BOT --list '[{}, {"book":true}]' --field fierce

Each configuration plays every session alone against the field (paired: same seeds). Prints PnL, se, paired diff vs the
first configuration, fills, notional and the PnL decomposition; --out writes a CSV.
"""
import argparse
import itertools
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from round6.sim import run as R


def job(args):
    path, configs, opts, seed = args
    K, H, roster, horizon, _ = R.round_cfg(opts)
    S = R.make_session(opts, seed)
    types = R.customer_types(roster)
    eng = dict(seed=seed, quote_every=opts.get("quote_every", "last"), cap=tuple(opts.get("cap", (0.003, 0.012))),
               cap_mult=opts.get("cap_mult", 1.0), hl_sigma=opts.get("hl_sigma", 0.4), damping=opts.get("damping", 0.01),
               horizon=horizon, version_on_trade=opts.get("version_on_trade", False),
               order_mode=opts.get("order_mode", "random"))
    out = []
    for cfg in configs:
        field = R.Field(opts.get("field", "informed"), types, seed, opts.get("field_scale", 1.0))
        res = R.run_session(K, S, [("me", R.load_dealer(path, cfg))], field=field, **eng)["me"]
        by = {"smart": 0, "dumb": 0, "neutral": 0}
        for c, v in res["by_cust"].items():
            by[types.get(c, "neutral")] += v[0]
        out.append({k: res[k] for k in ("pnl", "n_fill", "notional", "edge_fair", "inventory_pnl", "fees", "impact_cost",
                                        "pen_int", "pen_end", "pen_mr", "breaches", "halted", "n_errors")} | {"by": by})
    return seed, out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("bot")
    ap.add_argument("--grid", default=None)
    ap.add_argument("--list", default=None)
    ap.add_argument("--base", default="{}", help="params added to every configuration")
    ap.add_argument("--source", default="synth")
    ap.add_argument("--sessions", type=int, default=24)
    ap.add_argument("--intervals", type=int, default=200)
    ap.add_argument("--seed", type=int, default=5000)
    ap.add_argument("--field", default="informed")
    ap.add_argument("--round", default="r6")
    ap.add_argument("--opts", default="{}")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    base = json.loads(a.base)
    if a.grid:
        g = json.loads(a.grid)
        keys = list(g)
        configs = [dict(zip(keys, vals)) for vals in itertools.product(*(g[k] for k in keys))]
    elif a.list:
        configs = json.loads(a.list)
    else:
        configs = [{}]
    configs = [{**base, **c} for c in configs]
    opts = {"source": a.source, "intervals": a.intervals, "field": a.field, "round": a.round, **json.loads(a.opts)}
    t0 = time.time()
    jobs = [(a.bot, configs, opts, a.seed + s) for s in range(a.sessions)]
    with ProcessPoolExecutor(a.workers) as ex:
        results = list(ex.map(job, jobs))
    P = np.array([[r["pnl"] for r in out] for _, out in results])        # sessions x configs
    print(f"{a.bot} round={a.round} source={a.source} field={a.field} sessions={a.sessions} intervals={a.intervals} opts={a.opts} "
          f"base={a.base} ({time.time() - t0:.0f}s)")
    hdr = f"{'#':>3s} {'config':58s} {'pnl':>8s} {'se':>6s} {'diff':>7s} {'dse':>6s} {'ploss':>5s} {'fills':>6s} {'notional':>9s} " \
          f"{'edge':>8s} {'inv':>8s} {'impact':>7s} {'fees':>6s} {'pen':>6s} {'brch':>5s} {'dumb':>5s} {'neut':>5s} {'smart':>5s}"
    print(hdr)
    rows = []
    for j, cfg in enumerate(configs):
        col = [out[j] for _, out in results]
        m = lambda k: float(np.mean([c[k] for c in col]))
        d = P[:, j] - P[:, 0]
        row = {"config": json.dumps({k: v for k, v in cfg.items() if k not in base}), "pnl": P[:, j].mean(),
               "se": P[:, j].std(ddof=1) / np.sqrt(len(P)), "diff": d.mean(), "dse": d.std(ddof=1) / np.sqrt(len(P)),
               "ploss": float((P[:, j] <= 0).mean()), "fills": m("n_fill"), "notional": m("notional"), "edge": m("edge_fair"),
               "inv": m("inventory_pnl"), "impact": m("impact_cost"), "fees": m("fees"),
               "pen": m("pen_int") + m("pen_end") + m("pen_mr"), "breaches": m("breaches"),
               "dumb": np.mean([c["by"]["dumb"] for c in col]), "neutral": np.mean([c["by"]["neutral"] for c in col]),
               "smart": np.mean([c["by"]["smart"] for c in col]), "errors": sum(c["n_errors"] for c in col)}
        rows.append(row)
        print(f"{j:3d} {row['config'][:58]:58s} {row['pnl']:8.0f} {row['se']:6.0f} {row['diff']:7.0f} {row['dse']:6.0f} "
              f"{row['ploss']:5.2f} {row['fills']:6.0f} {row['notional']:9.0f} {row['edge']:8.0f} {row['inv']:8.0f} "
              f"{row['impact']:7.0f} {row['fees']:6.0f} {row['pen']:6.0f} {row['breaches']:5.1f} {row['dumb']:5.0f} "
              f"{row['neutral']:5.0f} {row['smart']:5.0f}" + (f"  ERR {row['errors']}" if row["errors"] else ""))
    if a.out:
        import csv
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        with open(a.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader(); w.writerows(rows)
    return rows


if __name__ == "__main__":
    main()
