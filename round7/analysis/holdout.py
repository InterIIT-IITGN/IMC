"""Train / holdout test of the R7 candidates.

    python round7/analysis/holdout.py --sessions 32 --intervals 400 --replay-seeds 12 [--export 3]

The R7 history (300 intervals) is split at interval SPLIT (150):
  train   intervals 1..150: fit the synthetic generator (per-product vol, formula gaps, start levels) and estimate every
          customer's accuracy (agreement of side with the 4-interval fair move). Nothing else is fitted.
  holdout intervals 151..300: replayed as a session of 139 intervals (room for close, settlement delay and look-ahead).

Tests (every candidate plays the same sessions, so differences are paired):
  synth    fresh synthetic sessions from the train fit, the same 12 customer ids with their train accuracies, events
           not foreseen by customers (live fact), solo against the informed rival field
  crowd    the same synthetic sessions, all candidates in ONE shared session (each competes with the others)
  holdout  the real second half, solo; candidates get the TRAIN roster as their prior (honest) and, separately, the
           submitted roster (estimated on all 300 intervals, so it has seen the holdout)
  train    the real first half replayed (in-sample reference)

--export N also writes N synthetic sessions in kit format (data/rfqs/events csv) to round7/results/synth_data/.
"""
import argparse
import copy
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from round6.sim import run as R  # noqa: E402
from round6.sim.kit6 import fit_synth  # noqa: E402
from round6.sim.market6 import synth_session, replay_session, ROSTER_R7, TICKS  # noqa: E402

SPLIT = 150
HOR = 4
FINAL = "round7/strategies/kalp_r7_final.py"
EXP = "round7/strategies/kalp_r7_exp.py"
CANDS = {
    "final": (FINAL, {}),
    "ord3_vol10": (FINAL, {"order_bonus": 3.0, "vol_bonus_bps": 10.0}),
    "ord4_vol8": (FINAL, {"order_bonus": 4.0, "vol_bonus_bps": 8.0}),
    "prior5000_a1.3": (FINAL, {"prior_strength": 5000.0, "alpha_scale": 1.3}),
    "prior1500": (FINAL, {"prior_strength": 1500.0}),
    "q10_0.5": (EXP, {"q10_mult": 0.5}),
    "r6_final(unported)": ("round6/final_submission/3089_round6.py", {}),
    "starter": ("r7/r7_participant.py", {}),
}
NO_ROSTER = {"r6_final(unported)", "starter"}


class Hist:
    pass


def estimate_roster(K, H, lo, hi):
    """Accuracy per customer on RFQs of intervals lo..hi (inclusive) whose 4-interval move lies inside the history."""
    r = H.rfqs
    r = r[(r.interval_id >= lo) & (r.interval_id <= hi)]
    t = r.interval_id.to_numpy(); j = r.product_id.map(K.idx).to_numpy(); s = np.where(r.side == "BUY", 1, -1)
    r0 = TICKS * (t - 1); r1 = r0 + TICKS * HOR
    ok = r1 < len(H.P)
    mv = np.sign(H.P[r1[ok], j[ok]] - H.P[r0[ok], j[ok]])
    nz = mv != 0
    agree = (mv[nz] == s[ok][nz])
    cust = r.customer_id.to_numpy()[ok][nz]
    return {c: float(agree[cust == c].mean()) for c in sorted(set(cust))}, {c: int((cust == c).sum()) for c in sorted(set(cust))}


def window(H, start_int):
    """History from interval start_int + 1 on, renumbered to start at interval 1."""
    W = Hist()
    W.P = H.P[TICKS * start_int:]
    rf = H.rfqs[H.rfqs.interval_id > start_int].copy()
    rf["interval_id"] = rf["interval_id"] - start_int
    W.rfqs = rf
    return W


def setup():
    K, H = R.kit("r7")
    Kt = copy.copy(K)
    Kt.name = "r7train"
    fitp = ROOT / "round6" / "sim" / "synth_r7train.json"
    if not fitp.exists():
        fitp.write_text(json.dumps(fit_synth(K, H, rows=slice(0, TICKS * SPLIT + 1))))
    train_roster, _ = estimate_roster(K, H, 1, SPLIT - HOR)
    return K, Kt, H, train_roster


def cand_params(name, prm, roster):
    if name in NO_ROSTER or roster is None:
        return prm
    return {**prm, "roster": roster}


def job(args):
    mode, seed, n_int, names, roster_mode = args
    K, Kt, H, train_roster = setup()
    types = R.customer_types(ROSTER_R7)
    if mode in ("synth", "crowd"):
        S = synth_session(Kt, n_int, seed, roster=train_roster, horizon=HOR, rfq_max=K.rfq_max, event_informed=False)
    elif mode == "holdout":
        S = replay_session(K, window(H, SPLIT), n_int=SPLIT - 11, seed=seed)
    else:  # train
        W = Hist(); W.P = H.P[:TICKS * SPLIT + 1]; W.rfqs = H.rfqs[H.rfqs.interval_id <= SPLIT]
        S = replay_session(K, W, n_int=SPLIT - 11, seed=seed)
    roster = train_roster if roster_mode == "train" else None
    eng = dict(seed=seed, quote_every="last", cap=(0.003, 0.012), cap_mult=1.0, hl_sigma=0.4, damping=0.01, horizon=HOR,
               order_mode="random")
    out = {}
    keys = ("pnl", "n_fill", "notional", "edge_fair", "inventory_pnl", "fees", "impact_cost", "breaches", "halted", "n_errors")
    if mode == "crowd":
        dealers = [(n, R.load_dealer(CANDS[n][0], cand_params(n, CANDS[n][1], roster))) for n in names]
        res = R.run_session(K, S, dealers, field=R.Field("informed", types, seed, 1.0), **eng)
        for n in names:
            out[n] = {k: res[n][k] for k in keys}
    else:
        for n in names:
            d = R.load_dealer(CANDS[n][0], cand_params(n, CANDS[n][1], roster))
            res = R.run_session(K, S, [("me", d)], field=R.Field("informed", types, seed, 1.0), **eng)["me"]
            out[n] = {k: res[k] for k in keys}
    return mode, roster_mode, seed, out


def report(title, results, names, base="final"):
    P = np.array([[r[n]["pnl"] for n in names] for r in results])
    b = names.index(base)
    print(f"\n### {title}  ({len(results)} sessions)")
    print(f"| candidate | mean PnL | se | diff vs final | dse | z | P(loss) | fills | notional | impact | breaches |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    rows = []
    for i, n in enumerate(names):
        d = P[:, i] - P[:, b]
        dse = d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else 0.0
        z = d.mean() / dse if dse > 0 else 0.0
        f = np.mean([r[n]["n_fill"] for r in results]); nt = np.mean([r[n]["notional"] for r in results])
        im = np.mean([r[n]["impact_cost"] for r in results]); br = np.mean([r[n]["breaches"] for r in results])
        print(f"| {n} | {P[:, i].mean():,.0f} | {P[:, i].std(ddof=1) / np.sqrt(len(P)):,.0f} | {d.mean():+,.0f} | {dse:,.0f} | "
              f"{z:+.1f} | {np.mean(P[:, i] <= 0):.2f} | {f:,.0f} | {nt:,.0f} | {im:,.0f} | {br:.1f} |")
        rows.append({"test": title, "candidate": n, "pnl": P[:, i].mean(), "se": P[:, i].std(ddof=1) / np.sqrt(len(P)),
                     "diff": d.mean(), "dse": dse, "z": z, "ploss": np.mean(P[:, i] <= 0), "fills": f, "notional": nt,
                     "impact": im, "breaches": br, "sessions": len(results)})
    return rows


def export(Kt, train_roster, seed, out, n_int=292):
    S = synth_session(Kt, n_int, seed, roster=train_roster, horizon=HOR, rfq_max=Kt.rfq_max, event_informed=False)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "r7_data.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_s", "round", "price_version"] + list(Kt.products))
        for i, row in enumerate(S.fair[:3001]):
            w.writerow([0.5 * i, i // 10 + 1, i + 1] + [f"{v:.4f}" for v in row])
    with open(out / "r7_rfqs.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["interval_id", "order_id", "customer_id", "product_id", "side", "quantity"])
        for k in range(1, n_int + 1):
            for o in S.orders[k]:
                w.writerow([k, o["order_id"], o["customer_id"], o["product_id"], o["side"], int(o["quantity"])])
    with open(out / "r7_events.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["product_id", "first_interval", "last_interval", "mean_abs_pct", "interval", "pct"])
        for e in S.events:
            p = e["public"]
            w.writerow([p["product_id"], p["first_interval"], p["last_interval"], p["mean_abs_pct"], e["interval"], round(e["x"], 4)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sessions", type=int, default=32)
    ap.add_argument("--intervals", type=int, default=400)
    ap.add_argument("--replay-seeds", type=int, default=12)
    ap.add_argument("--seed", type=int, default=9100)
    ap.add_argument("--export", type=int, default=0)
    ap.add_argument("--only", default="synth,crowd,holdout,train")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--out", default="round7/results/holdout")
    a = ap.parse_args()
    K, Kt, H, train_roster = setup()
    hold_roster, n_hold = estimate_roster(K, H, SPLIT + 1, 300 - HOR)
    print("## Customer accuracy: train half vs holdout half vs submitted roster (all 300 intervals)")
    print("| customer | train | holdout | submitted | holdout RFQs |")
    print("|---|---:|---:|---:|---:|")
    for c in sorted(train_roster, key=lambda c: -ROSTER_R7.get(c, 0.5)):
        print(f"| {c} | {train_roster[c]:.3f} | {hold_roster.get(c, float('nan')):.3f} | {ROSTER_R7.get(c, float('nan')):.3f} | {n_hold.get(c, 0)} |")
    tr = np.array([train_roster[c] for c in train_roster]); ho = np.array([hold_roster[c] for c in train_roster])
    print(f"corr(train, holdout) over 12 customers = {np.corrcoef(tr, ho)[0, 1]:.3f}")
    if a.export:
        for s in range(a.export):
            export(Kt, train_roster, a.seed + 1000 + s, ROOT / "round7" / "results" / "synth_data" / f"seed{a.seed + 1000 + s}")
        print(f"\nexported {a.export} synthetic sessions to round7/results/synth_data/")
    names = list(CANDS)
    only = a.only.split(",")
    jobs = []
    if "synth" in only:
        jobs += [("synth", a.seed + s, a.intervals, names, "train") for s in range(a.sessions)]
    if "crowd" in only:
        cn = [n for n in names if n not in NO_ROSTER]
        jobs += [("crowd", a.seed + s, a.intervals, cn, "train") for s in range(a.sessions)]
    if "holdout" in only:
        jobs += [("holdout", 500 + s, 0, names, "train") for s in range(a.replay_seeds)]
        jobs += [("holdout", 500 + s, 0, names, "submitted") for s in range(a.replay_seeds)]
    if "train" in only:
        jobs += [("train", 500 + s, 0, names, "train") for s in range(a.replay_seeds)]
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        res = list(ex.map(job, jobs))
    print(f"\n({len(jobs)} jobs, {time.time() - t0:.0f} s)")
    rows = []
    for mode, rm, title in [("synth", "train", f"Synthetic, solo, {a.intervals} intervals (train fit, same customers)"),
                            ("crowd", "train", f"Synthetic, all candidates in one shared session, {a.intervals} intervals"),
                            ("holdout", "train", "HOLDOUT (real intervals 151-289), solo, bots given the train roster"),
                            ("holdout", "submitted", "Holdout, solo, bots given the submitted roster (has seen the holdout)"),
                            ("train", "train", "Train half replayed (real intervals 1-139), in-sample reference")]:
        rr = [o for m, r, s, o in res if m == mode and r == rm]
        if rr:
            nm = list(rr[0])
            rows += report(title, rr, nm)
    out = ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / "results.csv", index=False)
    print(f"\nwrote {a.out}/results.csv")


if __name__ == "__main__":
    main()
