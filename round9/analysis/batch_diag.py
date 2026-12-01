"""The interval-open batch in real-time backtester sessions, measured against the EXACT clean prices (diagnostic only).

    python3 round9/analysis/batch_diag.py out/bt9_b --bot raj_v3 [--max 9]

Each session's clean price path (the generator's data.csv: prices without anyone's impact) is regenerated from its seed
(round8/backtest/gen_session.generate, same hidden settings as truth.json), so for every exchange fill:
    X   = log(screen / clean)            the outstanding impact on the screen when the order arrived (exact, all dealers)
    m_h = log(clean[t + h] / clean[t])   the clean move over the next h intervals (no settlement noise, no impact)
Per bot, by arrival rank inside the open batch: prem paid (-sgn X), slip, m1 / m5 markouts.
Then the hypothetical: a unit traded right AFTER the batch at the post-batch screen (clean x e^X_post), in the crowd's
direction (follow) or against it (fade), valued at the clean price 1 / 3 / 5 intervals later (impact gone, no fees).
Products touched by an event in the window are skipped. Not a ranking tool: it says where value sits, real time decides.
"""
import argparse
import glob
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from round8.backtest.gen_session import TICKS, Fit, generate  # noqa: E402


def clean_path(d, fit, rn):
    import importlib
    truth = json.load(open(os.path.join(d, "truth.json")))
    h = truth["hidden"]
    info = importlib.import_module(f"{rn}.{rn}_exchange").ROUND_INFO
    P, _, start = generate(fit, truth["seed"], truth["intervals"], int(h["HORIZON_INTERVALS"]), h["ROSTER"],
                           info["MAX_RFQS_PER_INTERVAL"], info["SETTLE_DELAY_INTERVALS"])
    assert start == truth["history_start_row"], "regenerated path differs from the session's"
    return P, truth


def one(d, fit, rn, bot, specs, caps):
    P, truth = clean_path(d, fit, rn)
    col = {p: i for i, p in enumerate(fit.products)}
    t = pd.read_csv(os.path.join(d, "trades.csv"), usecols=["time_utc", "interval_id", "dealer_id", "counterparty",
                                                           "product_id", "side", "quantity", "price", "reference_price",
                                                           "action_id"])
    t = t[t.counterparty == "exchange"].copy()
    t["ts"] = (pd.to_datetime(t.time_utc, format="ISO8601", utc=True) - pd.Timestamp(0, tz="UTC")) / pd.Timedelta(seconds=1)   # unit-safe (pandas 3 parses to ms)
    t = t.sort_values("ts")
    t["dt"] = t.ts - t.groupby("interval_id").ts.transform("min")
    # row of each fill: the session clock drifts (~2 ms per interval), so anchor every interval on its own fills. For
    # candidate first rows r0 (0..9 into the interval) and phases, rows advance every 0.5 s from the interval's first
    # fill; pick the (r0, phase) whose implied impacts log(screen / clean) of each product's first fill are smallest.
    col0 = {p: i for i, p in enumerate(fit.products)}
    rows = np.zeros(len(t), dtype=int)
    R0, SC = [], []
    jj = t.product_id.map(col0).to_numpy(); ref = np.log(t.reference_price.to_numpy()); dtv = t.dt.to_numpy()
    LP = np.log(P)
    for k, idx in t.groupby("interval_id").indices.items():
        sub_first = idx[~pd.Series(jj[idx]).duplicated().to_numpy()]
        best = None
        for r0 in range(TICKS):
            for ph in (0.0, 0.25):
                rr = TICKS * (k - 1) + r0 + np.floor((dtv[sub_first] + ph) / 0.5).astype(int)
                rr = np.minimum(rr, len(P) - 1)
                sc = np.median(np.abs(ref[sub_first] - LP[rr, jj[sub_first]]))
                if best is None or sc < best[0]:
                    best = (sc, r0, ph)
        _, r0, ph = best
        R0.append(r0); SC.append(best[0])
        rows[idx] = np.minimum(TICKS * (k - 1) + r0 + np.floor((dtv[idx] + ph) / 0.5).astype(int), len(P) - 1)
    t["row"] = rows
    print(f"  {os.path.basename(d)}: first fills on row {np.bincount(R0, minlength=TICKS).tolist()} of the interval, "
          f"median |impact| of first fills {np.median(SC)*1e4:.1f} bps", flush=True)
    ev = pd.read_csv(os.path.join(d, "events.csv"))
    bad = set()
    for _, e in ev.iterrows():
        for k in range(int(e.first_interval) - 6, int(e.last_interval) + 1):
            bad.add((e.product_id, k))
            for f, (idx, w) in fit.legs.items():
                if col[e.product_id] in set(idx.tolist()):
                    bad.add((f, k))
    t = t[[(p, k) not in bad for p, k in zip(t.product_id, t.interval_id)]]
    j = t.product_id.map(col).to_numpy()
    r = t.row.to_numpy()
    C = P[r, j]
    t["X"] = np.log(t.reference_price.to_numpy() / C)
    t["sgn"] = np.where(t.side == "BUY", 1.0, -1.0)
    nrow = len(P)
    for h in (1, 3, 5):
        rr = np.minimum(TICKS * (t.interval_id.to_numpy() - 1 + h), nrow - 1)
        t[f"m{h}"] = np.log(P[rr, j] / C)
    t["slip"] = np.log(t.reference_price / t.price) * t.sgn
    t = t.sort_values("ts")
    # the open batch: trades within 1 s of the interval's first exchange trade
    batch = t[t.dt <= 1.0]
    out = {}
    mb = batch[batch.dealer_id == bot]
    w = mb.quantity
    first = batch.groupby(["interval_id", "dealer_id"]).ts.min().reset_index()
    first["rank"] = first.groupby("interval_id").ts.rank(method="first")
    mb = mb.merge(first[["interval_id", "dealer_id", "rank"]], on=["interval_id", "dealer_id"])
    for lo, hi, name in ((1, 1, "1st"), (2, 4, "2-4"), (5, 9, "5-9"), (10, 99, "10+"), (1, 99, "all")):
        s = mb[(mb["rank"] >= lo) & (mb["rank"] <= hi)]
        if len(s):
            ww = s.quantity
            out[f"rank {name}"] = dict(units=float(ww.sum()), prem=float(np.average(-s.sgn * s.X, weights=ww) * 1e4),
                                     slip=float(np.average(-s.slip, weights=ww) * 1e4),
                                     m1=float(np.average(s.sgn * s.m1, weights=ww) * 1e4),
                                     m5=float(np.average(s.sgn * s.m5, weights=ww) * 1e4))
    # post-batch screen per (interval, product): X of the last batch fill plus its own push (capped), crowd direction
    lk = {p: math.log(specs[p]["liquidity"]) for p in specs}
    lo_, hi_ = min(lk.values()), max(lk.values())
    clo, chi = caps
    cap = {p: chi * (clo / chi) ** ((lk[p] - lo_) / (hi_ - lo_)) for p in specs}
    g = batch.groupby(["interval_id", "product_id"])
    last = g.tail(1)
    post = last.X + last.sgn * last.quantity / last.product_id.map(lambda p: specs[p]["liquidity"])
    post = np.clip(post, -last.product_id.map(cap), last.product_id.map(cap))
    crowd = g.apply(lambda s: float((s.sgn * s.quantity).sum()), include_groups=False)
    pb = pd.DataFrame({"interval_id": last.interval_id, "product_id": last.product_id, "Xpost": post.to_numpy(),
                       "m1": last.m1, "m3": last.m3, "m5": last.m5})
    pb["crowd"] = crowd.loc[list(zip(pb.interval_id, pb.product_id))].to_numpy()
    pb["d"] = np.sign(pb.crowd)
    pb = pb[pb.d != 0]
    res = {}
    # money: fade the push back to a target T (log) with q = (|Xpost| - T) k lots; each lot's gain = its fill's X - the
    # clean 5-interval move in the crowd's direction - fee; capacity ignored (an upper bound)
    kk = pb.product_id.map(lambda p: specs[p]["liquidity"]).to_numpy()
    px = np.exp(np.log(P[np.minimum(TICKS * (pb.interval_id.to_numpy() - 1), len(P) - 1), pb.product_id.map(col).to_numpy()]))
    A_ = (pb.Xpost * pb.d).to_numpy(); mv = (pb.m5 * pb.d).to_numpy()
    for T in (0.0035, 0.0050):
        q = np.floor(np.maximum(A_ - T, 0) * kk)
        gain = q * ((A_ + T) / 2 - mv - 2e-4) * px
        res[f"pot T={T*1e4:.0f}bp"] = dict(n=float((q > 0).sum()), push=float(q.sum()), follow_m1=float(gain.sum()),
                                           follow_m3=0.0, follow_m5=0.0, move5=0.0)
    for qlo, qhi in ((0, 10e-4), (10e-4, 25e-4), (25e-4, 50e-4), (50e-4, 1.0)):
        s = pb[(pb.Xpost * pb.d >= qlo) & (pb.Xpost * pb.d < qhi)]
        if len(s):
            # follow = buy in the crowd's direction at the post-batch screen: d (m_h - Xpost)
            res[f"push {qlo*1e4:.0f}-{qhi*1e4:.0f}bp"] = dict(n=len(s), push=float((s.Xpost * s.d).mean() * 1e4),
                                                            follow_m1=float((s.d * (s.m1 - s.Xpost)).mean() * 1e4),
                                                            follow_m3=float((s.d * (s.m3 - s.Xpost)).mean() * 1e4),
                                                            follow_m5=float((s.d * (s.m5 - s.Xpost)).mean() * 1e4),
                                                            move5=float((s.d * s.m5).mean() * 1e4))
    # the bot's order batches: the first action of each interval is the book, later ones are intra-interval (fades, trims)
    mine = t[t.dealer_id == bot].copy()
    mine["act"] = mine.action_id.astype(str).str.split(":").str[0]
    fa = mine.groupby("act").ts.min().rename("t_act")
    mine = mine.join(fa, on="act")
    mine["act_rank"] = mine.groupby("interval_id").t_act.rank(method="dense")
    for name, s_ in (("book (1st action)", mine[mine.act_rank == 1]), ("later actions", mine[mine.act_rank > 1])):
        if len(s_):
            ww = s_.quantity
            out[name] = dict(units=float(ww.sum()), prem=float(np.average(-s_.sgn * s_.X, weights=ww) * 1e4),
                             slip=float(np.average(-s_.slip, weights=ww) * 1e4),
                             m1=float(np.average(s_.sgn * s_.m1, weights=ww) * 1e4),
                             m5=float(np.average(s_.sgn * s_.m5, weights=ww) * 1e4))
            if name == "later actions":
                px = s_.price.to_numpy()
                gain = (s_.quantity * px * (-s_.sgn * s_.X + s_.sgn * s_.m5 - s_.slip.abs() - 2e-4)).sum()
                out[name]["money_m5"] = float(gain)
    # the bot's fills after the batch (intra-interval trades), by time after the interval's first trade
    late = t[(t.dealer_id == bot) & (t.dt > 1.0)]
    for lo, hi in ((1.0, 1.5), (1.5, 2.5), (2.5, 5.5)):
        s = late[(late.dt > lo) & (late.dt <= hi)]
        if len(s):
            ww = s.quantity
            out[f"after {lo:g}-{hi:g}s"] = dict(units=float(ww.sum()), prem=float(np.average(-s.sgn * s.X, weights=ww) * 1e4),
                                             slip=float(np.average(-s.slip, weights=ww) * 1e4),
                                             m1=float(np.average(s.sgn * s.m1, weights=ww) * 1e4),
                                             m5=float(np.average(s.sgn * s.m5, weights=ww) * 1e4))
    return out, res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--bot", default="raj_v3")
    ap.add_argument("--round", default="r9")
    ap.add_argument("--max", type=int, default=9)
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(ROOT, "round9", "analysis"))
    from book_diag import specs as load_specs
    sp = load_specs(a.round)
    fit = Fit(a.round)
    A = defaultdict(list); B = defaultdict(list)
    for d in sorted(glob.glob(os.path.join(a.dir, "s*")))[:a.max]:
        if not os.path.exists(os.path.join(d, "trades.csv")):
            continue
        caps = json.load(open(os.path.join(d, "truth.json")))["hidden"]["IMPACT_CAP"]
        o, r = one(d, fit, a.round, a.bot, sp, caps)
        for k, v in o.items():
            A[k].append(v)
        for k, v in r.items():
            B[k].append(v)
        print("done", d, flush=True)
    print(f"\n## {a.bot}: book fills in the open batch, by arrival rank (bps, unit-weighted; + = good for us)\n")
    print("| rank | units / session | prem | slip | m1 | m5 |\n|---|---:|---:|---:|---:|---:|")
    for k, vs in A.items():
        print(f"| {k} | {np.mean([v['units'] for v in vs]):,.0f} | " +
              " | ".join(f"{np.mean([v[x] for v in vs]):+.2f}" for x in ("prem", "slip", "m1", "m5")) +
              (f" | money (clean m5, after walk and fee) {np.mean([v['money_m5'] for v in vs]):+,.0f} / session" if "money_m5" in vs[0] else "") + " |")
    print("\n## After the batch: one unit in the crowd's direction at the post-batch screen (bps; fade = minus follow)\n")
    print("| crowd push | (interval, product) / session | mean push | follow m1 | follow m3 | follow m5 | clean move m5 |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for k, vs in B.items():
        print(f"| {k} | {np.mean([v['n'] for v in vs]):,.0f} | " +
              " | ".join(f"{np.mean([v[x] for v in vs]):+.2f}" for x in ("push", "follow_m1", "follow_m3", "follow_m5", "move5")) + " |")


if __name__ == "__main__":
    main()
