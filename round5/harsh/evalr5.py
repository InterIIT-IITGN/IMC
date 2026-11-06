"""Harsh R5 evaluation harness (engine = round5/sim/engine.py, validated against the organisers' engine).

    python round5/harsh/evalr5.py BOT[:json] [BOT ...] --source synth --sessions 24 --mode arena --field 2.0

mode solo : every bot plays alone against the statistical field (paired seeds) -> clean PnL comparisons.
mode arena: all bots in the SAME sessions (they compete for every RFQ) + the field.
A reference alpha book (harsh_r5_v2, quoting off) also runs in every session; it never quotes, so it changes nothing,
and gives REF = what a strong flow-alpha + gap book earns in that session.

Points (PS quadratic rule, N = 23, P = 1000): bots + rivals. Rival PnL scenarios (multiples of REF minus the subsidy
the field paid on the RFQs that team won):
    weak    every rival 0.40 x REF (gap arb only, nobody uses the flow)
    mixed   three rivals at 0.95 / 0.9 / 0.8 x REF, the rest 0.4
    strong  six rivals at 1.0 / 0.98 / 0.96 / 0.93 / 0.9 / 0.85 x REF, the rest 0.45
The most active field flow teams get the strongest multiples (pessimistic). Field teams get the field's orders / notional.
Sources: synth (round5/harsh/synth.py; --per RFQs/interval, --strength, --perm permutes customer types),
replay (history windows of --rows; 100 RFQs/interval)."""
import argparse
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round5.sim import engine as E, field as Fd, market as M, points as PT  # noqa: E402
from round5.sim.kit import load_kit, load_history  # noqa: E402
from round5.sim.run import load_bot  # noqa: E402
from round5.harsh import synth as SY  # noqa: E402

REFBOT = "round5/harsh/ref_alpha.py" + ':{"quote_on":false}'
SCEN = {"weak": [0.40] * 22,
        "mixed": [0.95, 0.9, 0.8] + [0.4] * 19,
        "strong": [1.0, 0.98, 0.96, 0.93, 0.9, 0.85] + [0.45] * 16,
        "elite": [1.0, 0.97, 0.95, 0.92, 0.9] + [0.45] * 17}
TYPES = {c: ("smart" if v > 0 else "dumb") for c, v in SY.TYPES.items()}


def session(src, seed, a):
    if src == "synth":
        return SY.make(seed, n_int=a["n_int"], per=a["per"], strength=a["strength"], perm=a["perm"],
                       gap_mult=a.get("gap_mult", 1.0), life=a.get("life", 20))
    K = load_kit("r5"); Xh, q = load_history("r5")
    lo, hi = a["rows"]; T = a["n_int"] * 10 + 4
    rng = np.random.default_rng(seed)
    starts = np.arange(lo, max(lo + 1, hi - T + 1), 10)
    st = int(starts[rng.integers(len(starts))])
    return K, M.replay_prices(K, Xh, st, T), M.history_rfqs(q, st // 10, a["n_int"])


def one(job):
    specs, labels, src, seed, a = job
    K, X, R = session(src, seed, a)
    fld = Fd.Field(K, scale=a["field"], n_int=a["n_int"])
    out = {}
    pairs = list(zip(labels, specs))
    groups = [[p] for p in pairs] if a["mode"] == "solo" else [pairs]
    ref = None
    for g in groups:
        bots = [(lab, load_bot(sp)) for lab, sp in g]
        if ref is None and not a.get("noref"):
            bots.append(("__ref__", load_bot(REFBOT)))
        res = E.run_session(K, X, R, bots, field=fld, n_int=a["n_int"], seed=seed, quote_every="tick", types=TYPES)
        for lab, _ in bots:
            d = res["dealers"][lab]; d.pop("final_pos", None)
            out[lab] = d
        if ref is None:
            ref = res["dealers"]["__ref__"]["pnl"] if "__ref__" in res["dealers"] else 0.0
        out.setdefault("__rivals__", res["rivals"])
    out["__refpnl__"] = ref
    return src, seed, out


def points(sessions, labels, scen, fld):
    teams = {}
    for lab in labels:
        d = [s[lab] for s in sessions]
        teams[lab] = (float(np.mean([x["pnl"] for x in d])), float(sum(x["cust_trades"] for x in d)),
                      float(sum(x["cust_notional"] for x in d)))
    ref = float(np.mean([s["__refpnl__"] for s in sessions]))
    rivals = sorted(fld.teams)[:max(0, 23 - len(labels))]
    act = sorted(rivals, key=lambda t: -sum(s["__rivals__"].get(t, [0, 0, 0])[0] for s in sessions))
    if scen == "elite":      # R4-style leaders: pure PnL teams (the least active flow teams) at the top multiples
        act = act[::-1]
    for t, m in zip(act, SCEN[scen]):
        sub = float(np.mean([s["__rivals__"].get(t, [0, 0, 0])[2] for s in sessions]))
        teams[t] = (m * ref - sub, float(sum(s["__rivals__"].get(t, [0, 0, 0])[0] for s in sessions)),
                    float(sum(s["__rivals__"].get(t, [0, 0, 0])[1] for s in sessions)))
    sc = PT.score(teams)
    names = list(teams)
    rk = [dict(zip(names, PT.ranks([teams[t][c] for t in names]))) for c in range(3)]
    return {lab: (sc[lab][0], sc[lab][1], sc[lab][2], sc[lab][3], rk[0][lab] + 1, rk[2][lab] + 1, rk[1][lab] + 1)
            for lab in labels}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--source", default="synth")
    ap.add_argument("--sessions", type=int, default=18)
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--per", type=int, default=150)
    ap.add_argument("--strength", type=float, default=1.0)
    ap.add_argument("--gap_mult", type=float, default=1.0)
    ap.add_argument("--perm", action="store_true")
    ap.add_argument("--life", type=int, default=20)
    ap.add_argument("--rows", default="0,1800")
    ap.add_argument("--field", type=float, default=1.0)
    ap.add_argument("--mode", default="solo")
    ap.add_argument("--seed0", type=int, default=11)
    ap.add_argument("--jobs", type=int, default=None)
    ap.add_argument("--labels", default=None)
    ap.add_argument("--noref", action="store_true")
    a = ap.parse_args()
    labels = a.labels.split(",") if a.labels else [f"b{i}" for i in range(len(a.bots))]
    args = {"n_int": a.intervals, "per": a.per, "strength": a.strength, "perm": a.perm, "gap_mult": a.gap_mult,
            "rows": tuple(int(x) for x in a.rows.split(",")), "field": a.field, "mode": a.mode, "noref": a.noref, "life": a.life}
    jobs = [(a.bots, labels, src, a.seed0 + s, args) for src in a.source.split(",") for s in range(a.sessions)]
    t = time.time()
    with Pool(a.jobs or min(16, os.cpu_count())) as p:
        res = p.map(one, jobs, chunksize=1)
    fld = Fd.Field(load_kit("r5"), scale=a.field, n_int=a.intervals)
    for src in a.source.split(","):
        S = [o for s_, _, o in res if s_ == src]
        print(f"\n== {src} {a.mode} field x{a.field} per {a.per} strength {a.strength} perm {a.perm} "
              f"int {a.intervals}: {len(S)} sessions, REF {np.mean([s['__refpnl__'] for s in S]):,.0f}")
        P = {sc: points(S, labels, sc, fld) for sc in SCEN}
        print(f"{'bot':6s} {'weak':>6s} {'mixed':>6s} {'strong':>6s} {'elite':>6s} | p/v/o ranks (strong pts)  |        PnL       sd  "
              f"orders  notional  giveaway    fees  pen maxms")
        for lab, spec in zip(labels, a.bots):
            d = [s[lab] for s in S]
            st = P["strong"][lab]
            path, _, js = spec.partition(":")
            print(f"{lab:6s} {P['weak'][lab][0]:6.0f} {P['mixed'][lab][0]:6.0f} {P['strong'][lab][0]:6.0f} {P['elite'][lab][0]:6.0f} | "
                  f"{st[4]:2d}/{st[5]:2d}/{st[6]:2d} ({st[1]:4.0f}/{st[2]:3.0f}/{st[3]:3.0f}) | "
                  f"{np.mean([x['pnl'] for x in d]):10,.0f} {np.std([x['pnl'] for x in d]):8,.0f} "
                  f"{np.mean([x['cust_trades'] for x in d]):7.0f} {np.mean([x['cust_notional'] for x in d]) / 1e6:8.1f}M "
                  f"{-np.mean([x['edge_ref'] for x in d]):9,.0f} {np.mean([x['fees'] for x in d]):7,.0f} "
                  f"{np.mean([x['penalties'] for x in d]):4.0f} {max(x['max_call'] for x in d) * 1000:5.0f}"
                  + (f" ERR {d[0]['errors'][:1]}" if any(x["errors"] for x in d) else "")
                  + f"  <- {Path(path).stem}{(':' + js) if js else ''}")
        tops = {t: (sum(s["__rivals__"].get(t, [0, 0, 0])[0] for s in S) / len(S),
                    sum(s["__rivals__"].get(t, [0, 0, 0])[1] for s in S) / len(S) / 1e6) for t in fld.teams}
        print(f"field: top orders/session {max(v[0] for v in tops.values()):.0f}, "
              f"top notional/session {max(v[1] for v in tops.values()):.1f}M")
    print(f"{len(res)} sessions in {time.time() - t:.0f}s")


if __name__ == "__main__":
    main()
