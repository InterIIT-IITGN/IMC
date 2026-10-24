"""Round 2 batch runner on the in-memory simulator (round2/sim/r2sim.py).

    # one bot, 200 synthetic sessions against the "mixed" field
    python round2/sim/run.py round2/strategies/skew_mm.py --sessions 200

    # paired comparison: each bot plays the SAME sessions separately (same prices, RFQs, field)
    python round2/sim/run.py botA.py botB.py --sessions 300 --field r1

    # arena: all bots in the same sessions (they compete for the same RFQs), plus the field
    python round2/sim/run.py botA.py botB.py --arena --field none

    # every field scenario, one table
    python round2/sim/run.py bot.py --field all --sessions 200

    # confirm on the organisers' price history (replay windows) instead of synthetic paths
    python round2/sim/run.py bot.py --source replay

    # a mix of toxic and normal customers: a named situation, several, or all of them
    python round2/sim/run.py bot.py --toxic heavy
    python round2/sim/run.py bot.py --toxic all --field mixed
    python round2/sim/run.py bot.py --toxic "toxic_frac=0.3,accuracy=0.9,horizon=20,id_mode=pool"

Bot spec: path[:JSON params], e.g. 'round2/strategies/skew_mm.py:{"edge": 0.05}'.
Fields: none, r1, tight, medium, wide, smart, mixed (r2sim.FIELDS), or "all".
Toxic situations: see TOXIC below, or "all".
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import math
import os
from pathlib import Path
import statistics as st
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from round2.sim.r2sim import FIELDS, run_session  # noqa: E402

REPLAY_ROWS = 1201 - 205   # a 20-interval session uses ~204 rows

# Situations for a population of toxic and normal customers (r2sim.ToxicCustomers).
TOXIC = {
    "clean": None,                                                            # R1: nobody informed
    "light": {"toxic_frac": 0.1, "accuracy": 0.7, "horizon": 10},
    "heavy": {"toxic_frac": 0.3, "accuracy": 0.85, "horizon": 10},
    "regime": {"toxic_frac": 0.3, "accuracy": 0.85, "horizon": 10, "p_active": 0.3},   # toxic now and then
    "fast": {"toxic_frac": 0.2, "accuracy": 0.8, "horizon": 2},              # info about the next move only
    "slow": {"toxic_frac": 0.2, "accuracy": 0.8, "horizon": 40},             # info about 4 intervals ahead
    "pool": {"toxic_frac": 0.2, "accuracy": 0.8, "horizon": 10, "id_mode": "pool", "n_customers": 200},
    "anon": {"toxic_frac": 0.2, "accuracy": 0.8, "horizon": 10, "id_mode": "anon"},  # ids useless
}


def parse_toxic(text):
    if not text:
        return {"clean": None}
    if text == "all":
        return dict(TOXIC)
    out = {}
    for part in text.split(";"):
        if part in TOXIC:
            out[part] = TOXIC[part]
            continue
        kw = {}
        for item in part.split(","):
            k, _, v = item.partition("=")
            kw[k.strip()] = v.strip() if k.strip() == "id_mode" else (int(v) if k.strip() in ("horizon", "n_customers") else float(v))
        out[part] = kw
    return out


def parse_bot(spec):
    path, _, params = spec.partition(":{")
    params = json.loads("{" + params) if params else {}
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"bot file not found: {path}")
    return p.stem + (("" if not params else " " + json.dumps(params, separators=(",", ":")))), str(p.resolve()), params


def _job(args):
    bots, kw = args
    try:
        return run_session(bots, **kw)
    except Exception as exc:  # noqa: BLE001
        return {"error": repr(exc), "meta": kw}


def sessions_for(a):
    out = []
    for i in range(a.sessions):
        seed = a.seed0 + i
        row = (seed * 97) % REPLAY_ROWS if a.source == "replay" else 0
        out.append((seed, row))
    return out


def run_batch(bot_groups, scenarios, a):
    """scenarios: [(field, toxic_name, toxic_kwargs)]; keys come back as ((field, toxic_name), group, seed)."""
    lo, hi = (float(x) for x in a.limit_offset.split(","))
    tasks, keys = [], []
    for field, tname, toxic in scenarios:
        for g, bots in enumerate(bot_groups):
            for seed, row in sessions_for(a):
                kw = dict(seed=seed, source=a.source, start_row=row, field=field, field_mult=a.field_mult,
                          intervals=a.intervals, rfqs=a.rfqs, limit_offset=(lo, hi), toxic=toxic,
                          vol_mult=a.vol_mult, gap_mult=a.gap_mult)
                tasks.append((bots, kw)); keys.append(((field, tname), g, seed))
    jobs = a.jobs or max(1, (os.cpu_count() or 2) - 1)
    if jobs > 1 and len(tasks) > 4:
        with ProcessPoolExecutor(max_workers=jobs) as ex:
            results = list(ex.map(_job, tasks, chunksize=max(1, len(tasks) // (jobs * 4))))
    else:
        results = [_job(t) for t in tasks]
    return list(zip(keys, results))


def mean_se(v):
    if not v:
        return float("nan"), float("nan")
    return st.mean(v), (st.pstdev(v) / math.sqrt(len(v)) if len(v) > 1 else 0.0)


COLS = [("pnl", "PnL"), ("edge_fair", "edge"), ("inventory", "inv"), ("exch_pnl", "exch"),
        ("penalties", "pen"), ("fees", "fees"), ("cust_units", "units"), ("cust_trades", "fills")]


def summarise(rows, label):
    line = f"{label:<34}"
    pn = [r["pnl"] for r in rows]
    m, se = mean_se(pn)
    line += f"{m:>9.2f} ±{se:<6.2f}"
    for k, _ in COLS[1:]:
        line += f"{st.mean(r[k] for r in rows):>9.2f}"
    stopped = sum(1 for r in rows if r["stopped"])
    edge_u = sum(r["edge_fair"] for r in rows) / max(1e-9, sum(r["cust_units"] for r in rows))
    line += f"{edge_u:>8.3f}{min(pn):>9.1f}{stopped:>5}"
    return line


def header():
    h = f"{'bot':<34}{'mean PnL':>9} {'±se':<6}"
    for _, name in COLS[1:]:
        h += f"{name:>9}"
    return h + f"{'edge/u':>8}{'worst':>9}{'stop':>5}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("bots", nargs="+")
    p.add_argument("--sessions", type=int, default=100)
    p.add_argument("--seed0", type=int, default=1)
    p.add_argument("--source", choices=["synth", "replay"], default="synth")
    p.add_argument("--field", default="mixed", help="scenario name, comma list, or 'all'")
    p.add_argument("--field-mult", type=float, default=1.0, help="scale every rival edge")
    p.add_argument("--arena", action="store_true", help="all bots in the same sessions")
    p.add_argument("--intervals", type=int, default=20)
    p.add_argument("--rfqs", type=int, default=50)
    p.add_argument("--limit-offset", default="0.03,0.30", help="customer hidden limit range lo,hi")
    p.add_argument("--toxic", default="", help="situation name(s) separated by ';', 'all', or k=v,k=v")
    p.add_argument("--vol-mult", type=float, default=1.0)
    p.add_argument("--gap-mult", type=float, default=1.0)
    p.add_argument("--jobs", type=int, default=0)
    p.add_argument("--dump", default="", help="save per-session results as JSON")
    a = p.parse_args()

    bots = [parse_bot(b) for b in a.bots]
    fields = list(FIELDS) if a.field == "all" else a.field.split(",")
    for f in fields:
        if f not in FIELDS:
            raise SystemExit(f"unknown field {f!r}; choose from {', '.join(FIELDS)}")
    groups = [bots] if a.arena or len(bots) == 1 else [[b] for b in bots]
    tox = parse_toxic(a.toxic)
    scenarios = [(f, t, tox[t]) for f in fields for t in tox]
    results = run_batch(groups, scenarios, a)

    errors = [r for _, r in results if "error" in r]
    if errors:
        print(f"{len(errors)} sessions failed, first: {errors[0]['error']}")
    by = {}
    for (scen, g, seed), r in results:
        if "error" in r:
            continue
        for label, d in r["dealers"].items():
            by.setdefault((scen, label), {})[seed] = d

    print(f"\n{a.sessions} sessions x {len(scenarios)} scenario(s), source={a.source}, {a.rfqs} RFQs x "
          f"{a.intervals} intervals, {'arena' if a.arena else 'separate'}")
    print("edge = customer edge vs settlement-formula fair; inv = fills marked fair->settlement; "
          "exch = exchange trades net of fees")
    for field, tname, _ in scenarios:
        scen = (field, tname)
        print(f"\n[field: {field} | customers: {tname}]")
        print(header())
        for b in bots:
            rows = list(by.get((scen, b[0]), {}).values())
            if not rows:
                continue
            print(summarise(rows, b[0][:34]))
            if "toxic_units" in rows[0]:
                tu = st.mean(r["toxic_units"] for r in rows)
                tp = st.mean(r["toxic_pnl"] for r in rows)
                print(f"{'':<34}  toxic fills: {tu:.0f} units/session, PnL on them {tp:+.2f}/session")
        if len(bots) > 1:
            base = by.get((scen, bots[0][0]), {})
            for b in bots[1:]:
                other = by.get((scen, b[0]), {})
                d = [other[s]["pnl"] - base[s]["pnl"] for s in base if s in other]
                m, se = mean_se(d)
                print(f"  paired {b[0][:30]} - {bots[0][0][:30]}: {m:+.2f} ± {se:.2f} "
                      f"(better in {sum(1 for x in d if x > 0)}/{len(d)})")
        for b in bots:
            rows = list(by.get((scen, b[0]), {}).values())
            stops = [r["stopped"] for r in rows if r["stopped"]]
            if stops:
                print(f"  ! {b[0]} stopped in {len(stops)} sessions, e.g. {stops[0]}")
            rej = {}
            for r in rows:
                for k, v in r["rejects"].items():
                    rej[k] = rej.get(k, 0) + v
            if rej:
                print(f"  ! {b[0]} rejects: {rej}")
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        with open(a.dump, "w") as f:
            json.dump([{"key": [list(k[0]), k[1], k[2]], **r} for k, r in results], f)
        print(f"\nsaved {a.dump}")


if __name__ == "__main__":
    main()
