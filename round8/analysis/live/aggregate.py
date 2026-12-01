"""Aggregate the per-session pickles of extract.py into tables (markdown + small CSVs).

    python round8/analysis/live/aggregate.py --round r7 --derived /live/derived/r7 --out round8/analysis/live/summary_r7
"""
import argparse
import glob
import os
import pickle

import numpy as np
import pandas as pd

FOCUS = {"r7": [7882, 7669, 5709, 2477, 3089, 2792, 9786, 3962], "r6": [7882, 2792, 3089, 8511, 3962]}
TB = ["0-0.1", "0.1-0.25", "0.25-0.5", "0.5-1", "1-2", "2-3.5", "3.5+"]


def md(df, fmt=None, index=False):
    df = df.copy()
    fmt = fmt or {}
    for c in df.columns:
        f = fmt.get(c)
        if f is None and pd.api.types.is_float_dtype(df[c]):
            f = "{:,.0f}"
        if f is not None:
            df[c] = df[c].map(lambda v, f=f: "" if pd.isna(v) else f.format(v))
    if index:
        df = df.reset_index()
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---:" if i else "---" for i in range(len(cols))) + "|"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(str(v) for v in r.to_numpy()) + " |")
    return "\n".join(lines)


def load(derived):
    Rs = []
    for f in sorted(glob.glob(os.path.join(derived, "session_*.pkl")), key=lambda x: int(x.split("_")[-1][:-4])):
        with open(f, "rb") as fh:
            Rs.append(pickle.load(fh))
    return Rs


def cat(Rs, key):
    return pd.concat([r[key] for r in Rs], ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", default="r7")
    ap.add_argument("--derived", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    Rs = load(a.derived)
    ns = len(Rs)
    focus = FOCUS[a.round]
    sc = pd.read_csv(f"{a.round}/scoring.csv").set_index("team")
    out = [f"# {a.round.upper()} live sessions: aggregated tables ({ns} sessions)\n",
           "All money figures per session (mean over sessions) unless noted. Decomposition: PnL = cust (slip + prem + alpha) "
           "+ exch (slip + prem + alpha) - fees - penalties; slip = edge vs the screen at the fill (exchange: walk-the-book "
           "cost), prem = estimated fair - screen (outstanding impact paid), alpha = settlement - estimated fair.\n"]

    # ---------- T1: team decomposition ----------
    T = cat(Rs, "teams")
    g = T.groupby("team")
    t1 = pd.DataFrame({
        "pnl": g.pnl.mean(), "sd": g.pnl.std(), "p_pos": g.pnl.apply(lambda x: (x > 0).mean()), "worst": g.pnl.min(),
        "cu_fills": g.cu_n.mean(), "cu_units": g.cu_units.mean(), "cu_notional_M": g.cu_notional.mean() / 1e6,
        "cu_slip": g.cu_slip.mean(), "cu_prem": g.cu_prem.mean(), "cu_alpha": g.cu_alpha.mean(),
        "ex_units": g.ex_units.mean(), "ex_notional_M": g.ex_notional.mean() / 1e6,
        "ex_slip": g.ex_slip.mean(), "ex_prem": g.ex_prem.mean(), "ex_alpha": g.ex_alpha.mean(),
        "fees": g.fees_paid.mean(), "pen": g.penalties_paid.mean(),
    })
    t1["cu_total"] = t1.cu_slip + t1.cu_prem + t1.cu_alpha
    t1["ex_gross"] = t1.ex_slip + t1.ex_prem + t1.ex_alpha
    t1["ex_net"] = t1.ex_gross - t1.fees
    t1["points"] = sc.total_points.reindex(t1.index)
    t1["prank"] = sc["rank"].reindex(t1.index)
    t1 = t1.sort_values("points", ascending=False)
    t1.to_csv(os.path.join(a.out, "teams.csv"))
    out.append("## T1. PnL decomposition per team (sorted by official points)\n")
    out.append(md(t1[["prank", "points", "pnl", "sd", "p_pos", "worst", "cu_total", "cu_slip", "cu_prem", "cu_alpha",
                      "ex_gross", "ex_slip", "ex_prem", "ex_alpha", "fees", "pen"]],
                  {"p_pos": "{:.2f}", "prank": "{:.0f}"}, index=True))
    out.append("\n### T1b. Volumes and per-unit economics\n")
    t1b = pd.DataFrame({
        "cu_fills": t1.cu_fills, "cu_units": t1.cu_units, "cu_notional_M": t1.cu_notional_M,
        "cu_edge_bps": (t1.cu_slip + t1.cu_prem) / (t1.cu_notional_M * 1e6) * 1e4,
        "cu_alpha_bps": t1.cu_alpha / (t1.cu_notional_M * 1e6) * 1e4,
        "ex_units": t1.ex_units, "ex_notional_M": t1.ex_notional_M,
        "ex_slip_bps": t1.ex_slip / (t1.ex_notional_M * 1e6) * 1e4,
        "ex_prem_bps": t1.ex_prem / (t1.ex_notional_M * 1e6) * 1e4,
        "ex_alpha_bps": t1.ex_alpha / (t1.ex_notional_M * 1e6) * 1e4,
        "ex_net_bps": t1.ex_net / (t1.ex_notional_M * 1e6) * 1e4,
    })
    out.append(md(t1b, {c: "{:.2f}" for c in t1b.columns if "bps" in c} | {"cu_notional_M": "{:.1f}", "ex_notional_M": "{:.0f}"},
                  index=True))

    # ---------- T2: customer flow by type ----------
    C = cat(Rs, "cust_team")
    ct = C.groupby(["team", "ctype"])[["n", "units", "notional", "slip", "prem", "alpha", "m1", "m4", "m5", "m6"]].sum() / ns
    ct["edge_bps"] = (ct.slip + ct.prem) / ct.notional * 1e4
    ct["alpha_bps"] = ct.alpha / ct.notional * 1e4
    hz = {"r7": "m4", "r6": "m5"}[a.round]
    ct["mark_h_bps"] = ct[hz] / ct.notional * 1e4
    ct["net"] = ct.slip + ct.prem + ct.alpha
    ct.to_csv(os.path.join(a.out, "cust_type.csv"))
    tot = ct.groupby("ctype")[["n", "units", "notional", "net"]].sum()
    out.append("\n## T2. Customer flow by customer type\n")
    out.append("All teams together (per session):\n")
    tot["edge_bps"] = ct.groupby("ctype").apply(lambda d: ((d.slip + d.prem).sum() / d.notional.sum()) * 1e4)
    tot["alpha_bps"] = ct.groupby("ctype").apply(lambda d: d.alpha.sum() / d.notional.sum() * 1e4)
    out.append(md(tot, {"edge_bps": "{:.2f}", "alpha_bps": "{:.2f}"}, index=True))
    out.append("\nFocus teams (fills share of that type, edge = slip+prem vs fair in bps of notional, alpha = fill->settlement, "
               f"mark_h = fill->+horizon ({hz})):\n")
    rows = []
    for tm in focus:
        for ty in ["smart", "normal", "dumb"]:
            if (tm, ty) not in ct.index:
                continue
            r = ct.loc[(tm, ty)]
            rows.append(dict(team=tm, ctype=ty, fills=r.n, share=r.n / tot.loc[ty, "n"], notional_M=r.notional / 1e6,
                             edge_bps=r.edge_bps, mark_h_bps=r.mark_h_bps, alpha_bps=r.alpha_bps, net=r.net))
    out.append(md(pd.DataFrame(rows), {"share": "{:.3f}", "notional_M": "{:.2f}", "edge_bps": "{:.2f}",
                                       "mark_h_bps": "{:.2f}", "alpha_bps": "{:.2f}"}))

    # ---------- T3: RFQ market ----------
    W = cat(Rs, "win_edges")
    RQ = cat(Rs, "rfq")
    rq = RQ.groupby(["ctype", "quantity"])[["n", "filled", "dq0"]].sum()
    rq["fill_rate"] = rq.filled / rq.n
    rq["dq_mean"] = RQ.groupby(["ctype", "quantity"]).apply(lambda d: (d.dq * d.n).sum() / d.n.sum())
    we = W.groupby(["ctype", "qbin"]).edge_bps.describe(percentiles=[0.1, 0.5, 0.9])
    rq = rq.join(we[["mean", "10%", "50%", "90%"]].rename_axis(["ctype", "quantity"]))
    rq["n"] = rq.n / ns
    rq["filled"] = rq.filled / ns
    out.append("\n## T3. RFQ market: fill rate, dealers quoting and the winner's edge vs fair (bps, dealer's view)\n")
    out.append(md(rq.drop(columns=["dq0"]), {"fill_rate": "{:.3f}", "dq_mean": "{:.1f}", "mean": "{:.2f}", "10%": "{:.2f}",
                                              "50%": "{:.2f}", "90%": "{:.2f}"}, index=True))
    rq.to_csv(os.path.join(a.out, "rfq_market.csv"))
    # winners' edge by team (focus) and type
    out.append("\nWinning edge vs fair by team and customer type (median / mean bps; independent vs formula products):\n")
    w2 = W[W.team.isin(focus)].groupby(["team", "ctype", "indep"]).edge_bps.agg(["size", "median", "mean"])
    w2["size"] = w2["size"] / ns
    out.append(md(w2, {"size": "{:,.0f}", "median": "{:.2f}", "mean": "{:.2f}"}, index=True))
    # winner concentration: share of fills per team
    shares = W.groupby("team").size() / len(W)
    out.append("\nShare of all customer fills: " + ", ".join(f"{t} {s:.3f}" for t, s in shares.sort_values(ascending=False).head(12).items()))
    # edge vs number of dealers quoting is in rfq only; size effect
    W["edge_bin"] = pd.cut(W.edge_bps, [-1e9, -20, -10, -5, -2, 0, 2, 5, 10, 1e9])
    eb = W.groupby(["ctype", "edge_bin"], observed=True).size().unstack(0) / ns
    out.append("\nDistribution of winning edges (fills per session):\n")
    out.append(md(eb, index=True))

    # ---------- T4: exchange timing ----------
    FI = cat(Rs, "first")
    fi = FI.groupby("team")[["first_share", "top3_share", "rank_mean", "t_first_p50", "lag_p50"]].mean()
    XS = cat(Rs, "ex_size")
    xs = XS.groupby("team")[["q_mean", "q_p90", "slip_bps", "pred_bps", "per_int", "prods"]].mean()
    SC = cat(Rs, "sigcorr").groupby("team")[["corr_sig_next"]].mean()
    t4 = fi.join(xs).join(SC)
    t4 = t4.reindex(t1.index)
    t4.to_csv(os.path.join(a.out, "exchange_timing.csv"))
    out.append("\n## T4. Exchange: who is first at the open, order sizes, walk-the-book cost\n")
    out.append("first_share = share of intervals in which the team's first exchange trade was the first of all teams; t_first = "
               "seconds after the open of the team's first trade (median); lag = behind the first team (median s); slip_bps = "
               "walk cost per notional; pred_bps = the no-cap walk cost for that size (the cap makes fills cheaper); "
               "corr_sig_next = corr of the team's net exchange units in interval i+1 with interval i's smart-minus-dumb "
               "customer flow on the same product.\n")
    out.append(md(t4, {"first_share": "{:.3f}", "top3_share": "{:.3f}", "rank_mean": "{:.1f}", "t_first_p50": "{:.3f}",
                       "lag_p50": "{:.3f}", "q_mean": "{:.1f}", "q_p90": "{:.0f}", "slip_bps": "{:.2f}", "pred_bps": "{:.2f}",
                       "per_int": "{:.0f}", "prods": "{:.0f}", "corr_sig_next": "{:.3f}"}, index=True))
    # time buckets
    XT = cat(Rs, "ex_tb")
    xt = XT.groupby(["team", "tb"])[["units", "notional", "slip", "prem", "alpha", "m1", "m4", "m6"]].sum() / ns
    xt.to_csv(os.path.join(a.out, "exchange_timebuckets.csv"))
    out.append("\n### T4b. Exchange trading by time after the interval open (focus teams; units share, and per notional in bps: "
               "prem = impact already on the screen, alpha = to settlement, net = slip+prem+alpha-fee)\n")
    fee_rate = {"r7": 2.0, "r6": 2.0}[a.round]
    rows = []
    for tm in focus:
        d = xt.loc[tm]
        u = d.units.sum()
        for tb, r in d.iterrows():
            rows.append(dict(team=tm, bucket_s=TB[int(tb)], units_share=r.units / u, units=r.units,
                             prem_bps=r.prem / r.notional * 1e4, alpha_bps=r.alpha / r.notional * 1e4,
                             m1_bps=r.m1 / r.notional * 1e4,
                             net_bps=(r.slip + r.prem + r.alpha) / r.notional * 1e4 - fee_rate))
    out.append(md(pd.DataFrame(rows), {"units_share": "{:.3f}", "prem_bps": "{:.2f}", "alpha_bps": "{:.2f}",
                                       "m1_bps": "{:.2f}", "net_bps": "{:.2f}"}))
    # by arrival rank
    XR = cat(Rs, "ex_rank")
    XR["rb"] = pd.cut(XR["rank"], [0, 1, 3, 6, 10, 15, 23], labels=["1", "2-3", "4-6", "7-10", "11-15", "16-23"])
    xr = XR.groupby("rb", observed=True)[["units", "notional", "prem", "alpha", "slip"]].sum()
    xr["prem_bps"] = xr.prem / xr.notional * 1e4
    xr["alpha_bps"] = xr.alpha / xr.notional * 1e4
    xr["net_bps"] = (xr.prem + xr.alpha + xr.slip) / xr.notional * 1e4 - fee_rate
    xr["units"] = xr.units / ns
    out.append("\n### T4c. All teams: exchange economics by the team's arrival rank in the interval\n")
    out.append(md(xr[["units", "prem_bps", "alpha_bps", "net_bps"]], {"prem_bps": "{:.2f}", "alpha_bps": "{:.2f}",
                                                                      "net_bps": "{:.2f}"}, index=True))
    # independent vs formula
    XK = cat(Rs, "ex_kind")
    xk = XK.groupby(["team", "indep"])[["units", "notional", "slip", "prem", "alpha", "fee"]].sum() / ns
    xk["net"] = xk.slip + xk.prem + xk.alpha - xk.fee
    xk["net_bps"] = xk.net / xk.notional * 1e4
    xk.to_csv(os.path.join(a.out, "exchange_kind.csv"))
    out.append("\n### T4d. Exchange by product kind (independent = True), focus teams\n")
    out.append(md(xk.loc[[t for t in focus if t in xk.index.get_level_values(0)]], {"net_bps": "{:.2f}"}, index=True))

    # ---------- T5: positions / limits / end of session ----------
    PO = cat(Rs, "pos")
    po = PO.groupby("team")[["gross_units_mean", "gross_notional_mean", "indep_gross_mean", "formula_gross_mean",
                             "at_end_lim_mean", "at_int_lim_mean", "at_mrisk_mean", "gross_notional_m10",
                             "gross_notional_end", "at_end_lim_final", "settle_gap"]].mean()
    GR = cat(Rs, "groups").groupby("team")[["g_at_lim", "g_over_end"]].mean()
    po = po.join(GR).reindex(t1.index)
    PH = cat(Rs, "phase")
    ph = PH.groupby(["team", "ex", "phase"])[["units"]].sum().unstack(["ex", "phase"]) / ns
    po["ex_units_last10"] = [ph.loc[t, ("units", True, 6)] + ph.loc[t, ("units", True, 7)] + ph.loc[t, ("units", True, 8)]
                             if t in ph.index else np.nan for t in po.index]
    po.to_csv(os.path.join(a.out, "positions.csv"))
    out.append("\n## T5. Inventory, limits and the close\n")
    out.append("gross = sum |position| at interval closes (mean over the session); at_end_lim = share of products at >= 90 % of "
               "the settlement limit; at_int_lim = >= 90 % of the interval limit; g_at_lim = groups at >= 90 % of their limit; "
               "settle_gap = final positions x (settlement - last screen).\n")
    out.append(md(po, {"at_end_lim_mean": "{:.3f}", "at_int_lim_mean": "{:.3f}", "at_mrisk_mean": "{:.3f}",
                       "at_end_lim_final": "{:.3f}", "g_at_lim": "{:.3f}", "g_over_end": "{:.2f}"}, index=True))

    # ---------- T6: equity path ----------
    EQ = np.stack([r["eq"].reindex(sorted(r["eq"].index)).to_numpy() for r in Rs])   # sessions x teams x (NI+1)
    teams_sorted = sorted(Rs[0]["eq"].index)
    blocks = [(0, 50), (50, 100), (100, 200), (200, 300), (300, 380), (380, 395), (395, 400)]
    rows = []
    for j, tm in enumerate(teams_sorted):
        e = EQ[:, j, :]
        final = T[T.team == tm].set_index("session").pnl
        r = {"team": tm}
        for lo, hi in blocks:
            r[f"{lo + 1}-{hi}"] = (e[:, hi] - e[:, lo]).mean()
        r["settle"] = (final.reindex([x["meta"]["session"] for x in Rs]).to_numpy() - e[:, -1]).mean()
        dd = np.maximum.accumulate(e, axis=1) - e
        r["maxDD"] = dd.max(axis=1).mean()
        rows.append(r)
    t6 = pd.DataFrame(rows).set_index("team").reindex(t1.index)
    t6.to_csv(os.path.join(a.out, "pnl_by_phase.csv"))
    out.append("\n## T6. PnL by phase of the session (mark-to-estimated-fair at interval closes; settle = settlement vs the "
               "fair estimate at the last close, incl. penalties)\n")
    out.append(md(t6, index=True))

    # ---------- T7: robustness ----------
    BR = cat(Rs, "breaches")
    br = BR.groupby("team").agg(breaches=("breach_count", "sum"), halted=("halted", "sum"))
    rb = pd.DataFrame({"timeouts": g.timeouts.sum(), "stopped": g.bot_stopped.sum()}).join(br).reindex(t1.index)
    out.append("\n## T7. Robustness (totals over all sessions)\n")
    out.append(md(rb, {"timeouts": "{:.0f}", "stopped": "{:.0f}", "breaches": "{:.0f}", "halted": "{:.0f}"}, index=True))

    # ---------- misc ----------
    fc = pd.DataFrame([r["fair_check"] for r in Rs])
    ip = np.stack([r["impact_path"] for r in Rs]).mean(axis=0)
    out.append(f"\n## Misc\n\nMean outstanding |impact| on the screen at closes (all products): {fc.impact_bps_mean.mean():.1f} bps; by "
               f"phase: " + ", ".join(f"{lo + 1}-{hi}: {ip[lo:hi].mean():.1f}" for lo, hi in blocks))
    rc = pd.DataFrame([r["rfq_count"] for r in Rs])
    out.append(f"\nRFQs per interval: mean {rc['mean'].mean():.1f}, max {rc['max'].max():.0f}")
    open(os.path.join(a.out, "tables.md"), "w").write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
