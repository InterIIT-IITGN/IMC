"""Paired evaluation of Round 6 bots in the fast engine.

    python -m round6.sim.run BOT[:{json params}] [BOT2 ...] --source synth --sessions 24 --intervals 400 --field informed
    python -m round6.sim.run r6/r6_participant.py round6/strategies/x.py --source replay --sessions 4

Every bot plays the same sessions (same seeds). --shared puts all bots in the same sessions (they compete for the flow
and share the impact book); otherwise each bot plays each session alone against the field.
"""
import argparse
import importlib.util
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from round6.sim import sdk6  # noqa: E402

sdk6.install()
from round6.sim.kit6 import load_kit, load_history, load_round  # noqa: E402
from round6.sim.market6 import synth_session, replay_session, ROSTER_R6, ROSTERS  # noqa: E402
from round6.sim.engine6 import run_session, Field, customer_types  # noqa: E402

_KITS = {}


def kit(name="r6"):
    """(kit, history) of a round, cached per process."""
    if name not in _KITS:
        _KITS[name] = load_round(name)
    return _KITS[name]


def round_cfg(opts):
    """Round-dependent defaults of a run: kit, history, roster, horizon, RFQ cap (overridable in opts)."""
    K, H = kit(opts.get("round", "r6"))
    roster = opts.get("roster") or ROSTERS[K.name]
    return K, H, roster, int(opts.get("horizon", K.horizon)), int(opts.get("rfq_max", K.rfq_max))


def parse_bot(spec):
    if ":" in spec and spec.split(":", 1)[1].lstrip().startswith("{"):
        path, params = spec.split(":", 1)
        return path, json.loads(params)
    return spec, {}


def load_dealer(path, params):
    name = "bot_" + str(abs(hash((path, json.dumps(params, sort_keys=True)))))
    spec = importlib.util.spec_from_file_location(name, str(ROOT / path) if not os.path.isabs(path) else path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.Dealer(**params)


def make_session(opts, seed):
    K, H, roster, horizon, rfq_max = round_cfg(opts)
    if opts["source"] == "replay":
        return replay_session(K, H, n_int=min(opts["intervals"], 289), seed=seed,
                              limit_bps=tuple(opts.get("limit_bps", (3.0, 25.0))))
    return synth_session(K, opts["intervals"], seed, vol_mult=opts.get("vol_mult", 1.0), roster=roster,
                         horizon=horizon, rfq_max=rfq_max,
                         rfq_mode=opts.get("rfq_mode", "uniform"), n_events=opts.get("n_events", 10),
                         event_mean=tuple(opts.get("event_mean", (0.5, 1.5))), limit_bps=tuple(opts.get("limit_bps", (3.0, 25.0))),
                         acc_mult=opts.get("acc_mult", 1.0),
                         event_informed=opts.get("event_informed", True), event_window=opts.get("event_window", 3))


def job(args):
    bots, opts, seed = args
    K, H, roster, horizon, _ = round_cfg(opts)
    S = make_session(opts, seed)
    types = customer_types(roster)
    eng = dict(seed=seed, quote_every=opts.get("quote_every", "last"), cap=tuple(opts.get("cap", (0.003, 0.012))),
               cap_mult=opts.get("cap_mult", 1.0), hl_sigma=opts.get("hl_sigma", 0.4), damping=opts.get("damping", 0.01),
               horizon=horizon, time_calls=opts.get("time_calls", False), cheat=opts.get("cheat", False), version_on_trade=opts.get("version_on_trade", False),
               order_mode=opts.get("order_mode", "random"), latency=opts.get("latency", 0.0), stale=opts.get("stale", 0.0))
    out = {}
    t0 = time.time()
    if opts.get("shared"):
        dealers = [(f"{i}", load_dealer(p, prm)) for i, (p, prm) in enumerate(bots)]
        field = Field(opts.get("field", "informed"), types, seed, opts.get("field_scale", 1.0))
        res = run_session(K, S, dealers, field=field, **eng)
        for i in range(len(bots)):
            out[i] = res[f"{i}"]
    else:
        for i, (p, prm) in enumerate(bots):
            field = Field(opts.get("field", "informed"), types, seed, opts.get("field_scale", 1.0))
            res = run_session(K, S, [("me", load_dealer(p, prm))], field=field, **eng)
            out[i] = res["me"]
    for v in out.values():
        v["secs"] = time.time() - t0
    return seed, out


def summarise(names, results, types):
    rows = []
    for i, name in enumerate(names):
        rs = [r[i] for _, r in results]
        pnl = np.array([r["pnl"] for r in rs])
        g = lambda k: np.mean([r[k] for r in rs])
        by = {"smart": [0, 0.0, 0.0, 0.0], "dumb": [0, 0.0, 0.0, 0.0], "neutral": [0, 0.0, 0.0, 0.0]}
        for r in rs:
            for c, v in r["by_cust"].items():
                t = types.get(c, "neutral"); by[t][0] += v[0]; by[t][1] += v[2]; by[t][2] += v[3]; by[t][3] += v[4]
        ns = len(rs)
        rows.append({"bot": name, "pnl": pnl.mean(), "sd": pnl.std(ddof=1) if ns > 1 else 0.0,
                     "se": pnl.std(ddof=1) / np.sqrt(ns) if ns > 1 else 0.0, "p_loss": float((pnl <= 0).mean()),
                     "fills": g("n_fill"), "notional": g("notional"), "edge": g("edge_fair"), "fees": g("fees"),
                     "impact": g("impact_cost"), "pen_int": g("pen_int"), "pen_end": g("pen_end"), "pen_mr": g("pen_mr"),
                     "breaches": g("breaches"), "halted": np.mean([r["halted"] for r in rs]), "inv": g("inventory_pnl"),
                     "ex_units": g("ex_units"), "errors": sum(r["n_errors"] for r in rs),
                     "err_sample": next((r["errors"] for r in rs if r["errors"]), []),
                     "by": {t: [v[0] / ns, v[1] / ns, v[2] / ns, v[3] / ns] for t, v in by.items()},
                     "pnls": pnl.tolist(), "max_call": max(r["max_call"] for r in rs), "secs": g("secs")})
    return rows


def print_rows(rows, base=None):
    print(f"{'bot':42s} {'pnl':>9s} {'se':>7s} {'sd':>8s} {'ploss':>5s} {'fills':>7s} {'notional':>10s} {'edge':>8s} "
          f"{'inv':>9s} {'fees':>7s} {'impact':>8s} {'pen_i':>7s} {'pen_e':>6s} {'pen_mr':>7s} {'brch':>5s} {'halt':>4s}")
    for r in rows:
        print(f"{r['bot'][-42:]:42s} {r['pnl']:9.0f} {r['se']:7.0f} {r['sd']:8.0f} {r['p_loss']:5.2f} {r['fills']:7.0f} "
              f"{r['notional']:10.0f} {r['edge']:8.0f} {r['inv']:9.0f} {r['fees']:7.0f} {r['impact']:8.0f} {r['pen_int']:7.0f} "
              f"{r['pen_end']:6.0f} {r['pen_mr']:7.0f} {r['breaches']:5.1f} {r['halted']:4.2f}")
    print("  flow by customer type: fills / notional / edge vs fair / 5-interval markout (per session)")
    for r in rows:
        s = "  ".join(f"{t}: {v[0]:6.0f} {v[1]:9.0f} {v[2]:7.0f} {v[3]:8.0f}" for t, v in r["by"].items())
        print(f"  {r['bot'][:30]:30s} {s}")
    if len(rows) > 1:
        print("  paired differences vs first bot:")
        a = np.array(rows[0]["pnls"])
        for r in rows[1:]:
            d = np.array(r["pnls"]) - a
            print(f"  {r['bot'][:42]:42s} diff {d.mean():9.0f} se {d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else 0:7.0f}")
    for r in rows:
        if r["errors"]:
            print(f"  ERRORS {r['bot']}: {r['errors']} e.g. {r['err_sample'][:2]}")
        if r["max_call"] > 0:
            print(f"  {r['bot'][:40]} max call {r['max_call'] * 1000:.0f} ms")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--source", default="synth")
    ap.add_argument("--sessions", type=int, default=12)
    ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--seed", type=int, default=1000)
    ap.add_argument("--field", default="informed")
    ap.add_argument("--round", default="r6", help="kit, history, roster, horizon and RFQ cap of this round (r6, r7, r8)")
    ap.add_argument("--shared", action="store_true")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--opts", default="{}", help="json: vol_mult, rfq_max, rfq_mode, n_events, event_mean, limit_bps, "
                                                 "acc_mult, horizon, cap, cap_mult, hl_sigma, damping, field_scale, quote_every")
    ap.add_argument("--out", default=None, help="json file for the per-session results")
    a = ap.parse_args(argv)
    opts = {"source": a.source, "intervals": a.intervals, "field": a.field, "shared": a.shared, "round": a.round,
            **json.loads(a.opts)}
    bots = [parse_bot(b) for b in a.bots]
    names = [b if len(b) < 80 else b[:77] + "..." for b in a.bots]
    seeds = [a.seed + s for s in range(a.sessions)]
    t0 = time.time()
    jobs = [(bots, opts, s) for s in seeds]
    if a.workers > 1 and len(jobs) > 1:
        with ProcessPoolExecutor(a.workers) as ex:
            results = list(ex.map(job, jobs))
    else:
        results = [job(j) for j in jobs]
    types = customer_types(round_cfg(opts)[2])
    rows = summarise(names, results, types)
    print(f"round={a.round} source={a.source} field={a.field} sessions={a.sessions} intervals={a.intervals} shared={a.shared} opts={a.opts} "
          f"({time.time() - t0:.0f}s)")
    print_rows(rows)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps({"opts": opts, "rows": rows}, default=float))
    return rows


if __name__ == "__main__":
    main()
