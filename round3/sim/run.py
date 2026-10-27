"""Batch runner for the Round 3 simulator: bots x customer situations x rival fields, paired on identical sessions.

    python round3/sim/run.py BOT [BOT ...] [--customers fit,clean,strong] [--field mixed,aware] [--sessions 100]
    python round3/sim/run.py 'round3/strategies/x.py:{"edge": 0.05}' round3/strategies/y.py --customers all
    python round3/sim/run.py BOT --source replay          # real history windows with the real RFQs (20 per interval)
    python round3/sim/run.py BOT_A BOT_B --shared         # all bots in the SAME sessions (they compete for the RFQs)

By default every bot plays its own copy of each session (same seed = same prices, RFQs and field), so variants of one bot do
not split the customer flow between them; --shared puts them all in one session, as the old runner did.

Columns: mean / sd / se of session PnL, losing sessions %, p5, customer fills and units, edge vs fair (what the quote earned
at fill time), informed PnL (fills from informed ids held to settlement), inventory PnL, exchange PnL, penalties.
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

from round3.sim import r3sim as S  # noqa: E402


def parse_bot(spec):
    path, _, params = spec.partition(":{")
    params = json.loads("{" + params) if params else {}
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"bot file not found: {path}")
    return p.stem + ("" if not params else " " + json.dumps(params, separators=(",", ":"))), str(p.resolve()), params


def _one(args):
    bots, kw, solo = args
    if not solo:
        return S.run_session(bots, **kw)["dealers"]
    out = {}
    for b in bots:
        out.update(S.run_session([b], **kw)["dealers"])
    return out


def run_many(bots, sessions, seed0, customers, field, source, jobs, solo=True, **kw):
    tasks = []
    for k in range(sessions):
        seed = seed0 + k
        t = dict(seed=seed, customers=customers, field=field, source=source, **kw)
        if source == "replay":
            t["start_row"] = (seed * 97) % (3000 - S.SETTLE_ROW - 2)
        tasks.append((bots, t, solo))
    if jobs == 1:
        return [_one(t) for t in tasks]
    with ProcessPoolExecutor(max_workers=jobs or max(1, (os.cpu_count() or 2) - 1)) as ex:
        return list(ex.map(_one, tasks, chunksize=4))


def summarise(rows, label):
    d = [r[label] for r in rows]
    pnl = [x["pnl"] for x in d]
    n = len(pnl)
    m, sd = st.mean(pnl), (st.stdev(pnl) if n > 1 else 0.0)
    q = sorted(pnl)
    mean = lambda k: st.mean(x[k] for x in d)
    return {"mean": m, "sd": sd, "se": sd / n ** 0.5, "lose": 100 * sum(p < 0 for p in pnl) / n, "p5": q[int(0.05 * (n - 1))],
            "fills": mean("cust_trades"), "units": mean("cust_units"), "notional": mean("cust_notional"),
            "edge": mean("edge_fair"), "informed": mean("informed_pnl"), "inv": mean("inventory"),
            "exch": mean("exch_pnl"), "pen": mean("penalties"), "stopped": sum(1 for x in d if x["stopped"])}


HEAD = (f"{'bot':<30}{'mean':>8}{'sd':>7}{'se':>6}{'lose%':>6}{'p5':>8}{'fills':>7}{'units':>7}{'edge':>8}"
        f"{'inform':>8}{'inv':>8}{'exch':>7}{'pen':>7}")


def line(label, s):
    return (f"{label[:30]:<30}{s['mean']:>8.1f}{s['sd']:>7.1f}{s['se']:>6.1f}{s['lose']:>6.0f}{s['p5']:>8.0f}{s['fills']:>7.0f}"
            f"{s['units']:>7.0f}{s['edge']:>8.1f}{s['informed']:>8.1f}{s['inv']:>8.1f}{s['exch']:>7.1f}{s['pen']:>7.1f}"
            + (f"  STOPPED x{s['stopped']}" if s["stopped"] else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--sessions", type=int, default=100)
    ap.add_argument("--seed0", type=int, default=1)
    ap.add_argument("--customers", default="fit", help=f"comma list from {tuple(S.CUSTOMERS)} or 'all'")
    ap.add_argument("--field", default="mixed", help=f"comma list from {tuple(S.FIELDS)} or 'all'")
    ap.add_argument("--source", default="synth", help="synth | replay")
    ap.add_argument("--rfqs", type=int, default=50)
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--shared", action="store_true", help="all bots in the same sessions (they compete for RFQs)")
    ap.add_argument("--drift-mult", type=float, default=None, help="scale the synthetic drift (0 = random walk)")
    ap.add_argument("--field-mult", type=float, default=None, help="scale the field's edges (0.5 = twice as tight)")
    ap.add_argument("--dump", default="")
    a = ap.parse_args()
    bots = [parse_bot(b) for b in a.bots]
    custs = list(S.CUSTOMERS) if a.customers == "all" else a.customers.split(",")
    fields = [f for f in S.FIELDS if f != "none"] if a.field == "all" else a.field.split(",")
    if a.source == "replay":
        custs = ["replay"]
    out = {}
    for f in fields:
        for c in custs:
            kw = {} if a.source == "replay" else {"rfqs": a.rfqs}
            if a.drift_mult is not None:
                kw["drift_mult"] = a.drift_mult
            if a.field_mult is not None:
                kw["field_mult"] = a.field_mult
            rows = run_many(bots, a.sessions, a.seed0, "fit" if c == "replay" else c, f, a.source, a.jobs,
                            solo=not a.shared, **kw)
            print(f"\n[customers {c} | field {f} | {a.sessions} sessions | {a.source}]")
            print(HEAD)
            for label, _, _ in bots:
                s = summarise(rows, label)
                out[f"{f}/{c}/{label}"] = s
                print(line(label, s))
    if a.dump:
        Path(a.dump).parent.mkdir(parents=True, exist_ok=True)
        json.dump(out, open(a.dump, "w"), indent=1)


if __name__ == "__main__":
    main()
