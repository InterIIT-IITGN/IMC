"""R5 arena: several candidate bots in the SAME sessions (they compete with each other and with the R4-calibrated field for
every RFQ), scored as one 23-team table with the PS-rule points (candidates + the strongest 23 - k field rivals).

    python round5/arena/arena.py BOT[:{json}] [BOT ...] --source replay,synth --rows 1800,3001 --sessions 16 --rounds 2

Per source and rival-arb scenario: points (mean, min over rounds), PnL/orders/notional components, ranks, and each bot's
PnL decomposition. Engine and field: round5/sim (README). Bots must define Dealer (organisers' API).
"""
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
from round5.sim.kit import load_kit  # noqa: E402
from round5.sim.run import _gap_sd, load_bot, make_session  # noqa: E402


def one(job):
    specs, labels, source, seed, n_int, rows, opts = job
    synth = M.load(M.HERE / "synth_r5.json") if source in ("synth", "synthflow") else None
    K, X, R, _, name = make_session(source, seed, n_int, rows, synth, None, opts.get("gap_mult", 1.0),
                                    opts.get("cust_strength", 1.0), opts.get("type_perm"), opts.get("rfqs"))
    fld = (Fd.BotField(K, scale=opts.get("field_scale", 1.0), n_int=n_int) if opts.get("field") == "bots"
           else Fd.Field(K, scale=opts.get("field_scale", 1.0), n_int=n_int))
    bots = [(lab, load_bot(sp)) for sp, lab in zip(specs, labels)]
    t0 = time.perf_counter()
    res = E.run_session(K, X, R, bots, field=fld, n_int=n_int, seed=seed, quote_every=opts.get("quote_every", "tick"),
                        types=M.TYPES.get("r5"))
    res["refarb"] = Fd.refarb(K, X, n_int, a=2.0, b=0.25, sd=_gap_sd(K, X))[0]
    res["wall"] = time.perf_counter() - t0
    for d in res["dealers"].values():
        d.pop("final_pos", None)
    res.pop("settle", None); res.pop("draws", None)
    return source, seed, opts["round"], res


def table(sessions, labels, fld, arb_mult, cost_scale=1.0, full=False):
    k = len(labels)
    rivals = sorted(fld.teams, key=lambda t: -fld.arb_ratio[t])[:23 - k]
    teams = {}
    for lab in labels:
        d = [s["dealers"][lab] for s in sessions]
        teams[lab] = (float(np.mean([x["pnl"] for x in d])), float(sum(x["cust_trades"] for x in d)),
                      float(sum(x["cust_notional"] for x in d)))
    for t in rivals:
        pnl = np.mean([arb_mult * fld.arb_ratio[t] * s["refarb"] - cost_scale * s["rivals"].get(t, [0, 0, 0])[2]
                       for s in sessions])
        teams[t] = (float(pnl), float(sum(s["rivals"].get(t, [0, 0, 0])[0] for s in sessions)),
                    float(sum(s["rivals"].get(t, [0, 0, 0])[1] for s in sessions)))
    sc = PT.score(teams)
    if full:
        return teams, sc
    names = list(teams)
    rk = {c: dict(zip(names, PT.ranks([teams[t][c] for t in names]))) for c in range(3)}
    return {lab: {"points": sc[lab][0], "pnl_pts": sc[lab][1], "vol_pts": sc[lab][2], "ord_pts": sc[lab][3],
                  "rank_pnl": rk[0][lab] + 1, "rank_vol": rk[2][lab] + 1, "rank_ord": rk[1][lab] + 1} for lab in labels}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bots", nargs="+")
    ap.add_argument("--source", default="replay,synth")
    ap.add_argument("--rows", default="1800,3001")
    ap.add_argument("--sessions", type=int, default=12)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--intervals", type=int, default=100)
    ap.add_argument("--arb", default="1.0,1.506,2.4")
    ap.add_argument("--opts", default="{}")
    ap.add_argument("--seed0", type=int, default=7)
    ap.add_argument("--jobs", type=int, default=None)
    ap.add_argument("--dump", default=None)
    a = ap.parse_args()
    opts = json.loads(a.opts)
    labels = [Path(b.partition(":")[0]).stem + (("+" + str(i)) if a.bots[:i].count(b) else "") for i, b in enumerate(a.bots)]
    labels = [l if labels.count(l) == 1 else f"{l}#{i}" for i, l in enumerate(labels)]
    rows = tuple(int(x) for x in a.rows.split(","))
    jobs = [(a.bots, labels, src, a.seed0 + 1000 * r + s + {"synth": 500000, "synthflow": 700000}.get(src, 0), a.intervals, rows,
             {**opts, "round": r}) for src in a.source.split(",") for r in range(a.rounds) for s in range(a.sessions)]
    t = time.time()
    with Pool(a.jobs or os.cpu_count()) as p:
        out = p.map(one, jobs, chunksize=1)
    by = {}
    for src, seed, r, res in out:
        by.setdefault((src, r), []).append(res)
    fld = (Fd.BotField(load_kit("r5"), n_int=a.intervals) if opts.get("field") == "bots"
           else Fd.Field(load_kit("r5"), scale=opts.get("field_scale", 1.0), n_int=a.intervals))
    arbs = [float(x) for x in a.arb.split(",")]
    report = {}
    for src in a.source.split(","):
        ses_all = [s for (sr, r), v in by.items() if sr == src for s in v]
        print(f"\n=== {src}: {len(ses_all)} sessions x {len(labels)} bots in the same sessions "
              f"(rounds of {a.sessions}; field scale {opts.get('field_scale', 1.0)})")
        print(f"{'bot':28s} " + " ".join(f"pts@{x:<5g}" for x in arbs) + "   pnl/vol/ord pts @1.506   ranks p/v/o @1.506   "
              "PnL/session      sd  orders  notional   giveaway    fees  pen  maxcall")
        for lab in labels:
            pts = {}
            for am in arbs:
                rs = [table(v, labels, fld, am)[lab] for (sr, r), v in by.items() if sr == src]
                pts[am] = rs
            mid = pts[1.506] if 1.506 in pts else pts[arbs[0]]
            d = [s["dealers"][lab] for s in ses_all]
            line = (f"{lab:28s} " + " ".join(f"{np.mean([x['points'] for x in pts[am]]):8.0f}" for am in arbs) +
                    f"   {np.mean([x['pnl_pts'] for x in mid]):5.0f}/{np.mean([x['vol_pts'] for x in mid]):4.0f}/"
                    f"{np.mean([x['ord_pts'] for x in mid]):4.0f}        "
                    f"{np.mean([x['rank_pnl'] for x in mid]):4.1f}/{np.mean([x['rank_vol'] for x in mid]):4.1f}/"
                    f"{np.mean([x['rank_ord'] for x in mid]):4.1f}   "
                    f"{np.mean([x['pnl'] for x in d]):11.0f} {np.std([x['pnl'] for x in d]):8.0f} "
                    f"{np.mean([x['cust_trades'] for x in d]):7.0f} {np.mean([x['cust_notional'] for x in d]) / 1e6:8.1f}M "
                    f"{-np.mean([x['edge_ref'] for x in d]):10.0f} {np.mean([x['fees'] for x in d]):7.0f} "
                    f"{np.mean([x['penalties'] for x in d]):4.0f} {max(x['max_call'] for x in d) * 1000:6.1f}ms"
                    + (f"  ERR {sum(len(x['errors']) for x in d)}" if any(x['errors'] for x in d) else ""))
            print(line)
            report[(src, lab)] = {str(am): float(np.mean([x["points"] for x in pts[am]])) for am in arbs}
    # full scoring tables (r4/scoring.csv columns + extras), averaged over rounds; sums are per round of --sessions sessions
    import pandas as pd
    outdir = Path(a.dump).parent if a.dump else ROOT / "round5" / "arena" / "results"
    outdir.mkdir(parents=True, exist_ok=True)
    for src in a.source.split(","):
        for am in arbs:
            rows = []
            for (sr, r), v in by.items():
                if sr != src:
                    continue
                teams, sc = table(v, labels, fld, am, full=True)
                for tm, (pnl, orders, notl) in teams.items():
                    if tm in labels:
                        d = [s["dealers"][tm] for s in v]
                        giv = np.mean([-x["edge_ref"] for x in d]); fees = np.mean([x["fees"] for x in d])
                        pen = np.mean([x["penalties"] for x in d]); sd = np.std([x["pnl"] for x in d])
                    else:
                        giv = np.mean([s["rivals"].get(tm, [0, 0, 0])[2] for s in v]); fees = pen = sd = np.nan
                    rows.append({"round": r, "team": tm, "mean_pnl": pnl, "pnl_sd": sd, "customer_notional": notl,
                                 "customer_orders": orders, "orders_per_session": orders / len(v),
                                 "notional_per_session": notl / len(v), "giveaway_per_session": giv, "fees": fees,
                                 "penalties": pen, "points_pnl": sc[tm][1], "points_volume": sc[tm][2],
                                 "points_orders": sc[tm][3], "total_points": sc[tm][0]})
            T = pd.DataFrame(rows).groupby("team").mean(numeric_only=True).drop(columns="round")
            T = T.sort_values("total_points", ascending=False)
            T.insert(0, "rank", np.arange(1, len(T) + 1))
            f = outdir / f"scoring_{src}_arb{am:g}.csv"
            T.round(2).to_csv(f)
            if am == 1.506 or len(arbs) == 1:
                with pd.option_context("display.width", 300, "display.max_columns", 30):
                    print(f"\n--- scoring table: {src}, rival arb x{am:g} (mean of {a.rounds} rounds; orders and notional summed over "
                          f"{a.sessions} sessions per round) -> {f}")
                    print(T.round(1).to_string())
    print(f"\n{len(out)} sessions in {time.time() - t:.0f}s")
    if a.dump:
        Path(a.dump).write_text(json.dumps({f"{k[0]}|{k[1]}": v for k, v in report.items()}))


if __name__ == "__main__":
    main()
