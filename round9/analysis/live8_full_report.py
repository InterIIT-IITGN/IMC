"""Tables from live8_full.py's per-session pickles (all values per session; bps = of the notional traded).

    python round9/analysis/live8_full.py report out/live8full > round9/results/live8_full.txt
"""
import glob
import pickle

import numpy as np
import pandas as pd

TOP = ["7882", "5709", "4389", "5624", "2152", "8511", "3089", "4860", "7669", "9786", "2792"]
MK = ["s0.5", "s1", "s2", "s5", "m0", "m1", "m2", "m5", "m10", "m25", "m50", "mS"]


def pr(title, df, r=1):
    print(f"\n## {title}")
    print(df.round(r).to_string())


def cat(Rs, k):
    x = pd.concat([R[k] for R in Rs])
    return x.groupby(level=list(range(x.index.nlevels)), observed=True).sum() / len(Rs)


def bps(x, fee=True):
    """Value columns -> bps of notional: edge at the fill and the net PnL if the position were marked h later."""
    nt = x.nt
    o = pd.DataFrame({"n": x.n, "q/fill": x.qa / x.n, "nt_M": nt / 1e6, "edge": x.edge / nt * 1e4, "slip": x.slip / nt * 1e4,
                      "prem": x.prem / nt * 1e4, "fee": x.fee / nt * 1e4, "sig": x.sig / nt * 1e4, "imp": x.imp / nt * 1e4})
    f = x.fee if fee else 0.0
    for h in MK:
        o["net_" + h] = (x.edge + x[h] - f) / nt * 1e4
    o["net_k_mS"] = (x.edge + x.mS - f) / 1e3
    o["net_k_m5"] = (x.edge + x.m5 - f) / 1e3
    return o


def report(od):
    Rs = [pickle.load(open(f, "rb")) for f in sorted(glob.glob(f"{od}/s*.pkl"))]
    n = len(Rs)
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 60); pd.set_option("display.max_rows", 600)
    print(f"# R8 live, {n} sessions; every number is per session unless it says otherwise. Teams by mean PnL.")
    F = pd.concat([R["final"] for R in Rs])
    g = F.groupby(level=0)
    ov = pd.DataFrame({"pnl_k": g.pnl.mean() / 1e3, "sd_k": g.pnl.std() / 1e3, "rank": g["rank"].mean(),
                       "cust_fills": g.customer_trades.mean(), "cust_nt_M": g.customer_notional.mean() / 1e6,
                       "ex_fills": g.exchange_trades.mean(), "ex_nt_M": g.exchange_notional.mean() / 1e6,
                       "fees_k": g.fees_paid.mean() / 1e3, "pen_k": g.penalties_paid.mean() / 1e3}).sort_values("pnl_k", ascending=False)
    order = ov.index.tolist()
    pr("0 Overview", ov)

    # 1 PnL = trading (vs the closing fair of the trade's interval) + holding (close to close) + settlement - fees - penalties
    P = pd.concat([R["pos"] for R in Rs]).groupby(level=0).mean().reindex(order)
    d = pd.DataFrame({"trade_ex_k": P.trade_ex / 1e3, "trade_cu_k": (P.trade - P.trade_ex) / 1e3, "hold_k": P.hold / 1e3,
                      "settle_k": P.settle / 1e3, "fees_k": -P.fees / 1e3, "pen_k": -ov.pen_k, "pnl_k": ov.pnl_k})
    d["hold_leg_k"] = P.hold_leg / 1e3
    d["hold_formula_k"] = P.hold_formula / 1e3
    pr("1 Where the PnL comes from: trading at the fill (vs that interval's closing fair) + holding positions between interval "
       "closes + settlement - fees - penalties (sums to the official PnL)", d)
    ph = P[[c for c in P.columns if c.startswith("hold_") and c[5].isdigit()]] / 1e3
    pr("1b Holding PnL by phase of the session (k)", ph)

    # 2 FIFO holding times
    f = cat(Rs, "fifo")
    for tm in ["ALL"] + TOP:
        x = f if tm == "ALL" else f.loc[tm]
        if tm == "ALL":
            x = x.groupby(level=[1, 2, 3], observed=True).sum()
        a = x.groupby(level=0, observed=True).sum()
        print(f"\n## 2 {tm}: FIFO-matched units by holding time (open -> close): units per session, share, PnL (k, ex fees), PnL per unit")
        t = pd.DataFrame({"units": a.q, "share_%": a.q / a.q.sum() * 100, "pnl_k": a.pnl / 1e3, "per_unit": a.pnl / a.q})
        print(t.round(2).to_string())
        if tm != "ALL":
            b = x.groupby(level=[1, 2], observed=True).sum()
            print(f"-- {tm} by how the unit was opened and closed (ex = exchange, cu = customer)")
            print(pd.DataFrame({"units": b.q, "pnl_k": b.pnl / 1e3, "per_unit": b.pnl / b.q}).round(2).to_string())
    hb = f.groupby(level=[0, 1], observed=True).sum()
    tt = hb.pnl.unstack() / 1e3
    pr("2z PnL (k, ex fees) by holding time, all teams", tt.reindex(order))
    uu = (hb.q.unstack().div(hb.q.groupby(level=0).sum(), axis=0) * 100)
    pr("2y Share of units (%) by holding time, all teams", uu.reindex(order))

    # 3-4 markouts
    E = cat(Rs, "ex_team").reindex(order)
    pr("3 Exchange fills: edge at the fill, then net (edge + markout - fee) if marked h later; s = seconds, m = interval closes, "
       "mS = settlement", bps(E))
    C = cat(Rs, "cu_team").reindex(order)
    pr("4 Customer fills: same columns (no fee)", bps(C, fee=False))

    # 5 timing within the interval
    tb = cat(Rs, "ex_tb")
    for tm in TOP:
        pr(f"5 {tm} exchange by seconds after the interval's first fill", bps(tb.loc[tm])[["n", "q/fill", "nt_M", "edge", "sig", "imp",
                                                                                          "net_s1", "net_m0", "net_m5", "net_mS", "net_k_m5", "net_k_mS"]])
    z = tb.groupby(level=[0, 1], observed=True).nt.sum().unstack()
    pr("5z Share of exchange notional (%) by seconds after the interval's first fill", (z.div(z.sum(axis=1), axis=0) * 100).reindex(order))

    # 6 what triggers the exchange trades
    for key, lab in (("ex_sigb", "our ex-ante RFQ signal in the trade's direction (bps)"),
                     ("ex_impb", "outstanding impact in the trade's direction (bps; + = chasing a push, - = fading it)"),
                     ("ex_qb", "fill size (lots)"), ("ex_ac", "adding to / cutting the position"), ("ex_fm", "leg vs formula product"),
                     ("ex_lim", "position after the fill vs the session limit"), ("ex_ph", "phase of the session")):
        x = cat(Rs, key)
        for tm in TOP[:7]:
            pr(f"6 {tm} exchange by {lab}", bps(x.loc[tm])[["n", "q/fill", "nt_M", "edge", "sig", "imp", "net_s1", "net_m0", "net_m5",
                                                                "net_mS", "net_k_m5", "net_k_mS"]])
    x = cat(Rs, "ex_tb_sigb")
    for tm in TOP[:4] + ["3089"]:
        y = x.loc[tm]
        pr(f"6t {tm}: exchange notional (M) by time x signal", (y.nt / 1e6).unstack())
        pr(f"6u {tm}: net PnL k at settlement by time x signal", ((y.edge + y.mS - y.fee) / 1e3).unstack())

    # 7 speed
    L = pd.concat([R["lag_q"] for R in Rs]).groupby(level=0, observed=True).median() * 1e3
    ft = cat(Rs, "first_tick")
    pr("7 Reaction to the clean price tick (10 a interval): lag of a team's first fill after a tick behind anyone's first fill (ms, "
       "median over sessions of the session quantile); ticks traded and share first", L.join(ft.assign(first_share=ft["sum"] / ft["size"] * 100)).reindex(order))
    lg = cat(Rs, "ex_lagb")
    for tm in TOP[:6] + ["3089"]:
        pr(f"7b {tm} exchange fills by delay after the tick's first fill", bps(lg.loc[tm])[["n", "nt_M", "edge", "sig", "imp", "net_s1", "net_m5",
                                                                                         "net_mS", "net_k_mS"]])
    fm = cat(Rs, "first")
    pr("7c First exchange fill of each (product, interval): who and how it paid", bps(fm)[["n", "q/fill", "nt_M", "edge", "sig", "imp",
                                                                                          "net_s1", "net_m5", "net_mS", "net_k_mS"]].reindex(order))
    # 8 orders
    o = cat(Rs, "orders_qb")
    pr("8 Exchange orders by size (lots; one order = fills of one action batch on one product): orders per session", o["size"].unstack().reindex(order))
    b = cat(Rs, "batches")
    pr("8b Action batches per session and products per batch", pd.DataFrame({"batches": b.n, "per_interval": b.n / 400,
                                                                               "prods_per_batch": b.prods / n}).reindex(order), 2)
    # 9 positions
    cols = ["gross_M", "util", "at_lim", "final_util", "final_gross_M", "corr_sig"] + [f"corr_m{h}" for h in (1, 5, 20, 50)] + \
           [f"hold_m{h}" for h in (1, 5, 20, 50)] + [f"ac{h}" for h in (1, 5, 20, 50)]
    pr("9 Positions at interval closes: gross held (M), mean |pos| / session limit, share at the limit, at the end; correlation with "
       "our signal and with the next h intervals' move; gain per unit held over h (bps); autocorrelation of positions h apart", P[cols], 3)

    # 10 customers
    cn = cat(Rs, "cu_nb")
    for tm in TOP:
        pr(f"10 {tm} customer fills by notional", bps(cn.loc[tm], False)[["n", "nt_M", "edge", "sig", "net_m0", "net_m5", "net_mS", "net_k_mS"]])
    for key in ("cu_ct", "cu_sigb", "cu_ac", "cu_lim", "cu_ph"):
        x = cat(Rs, key)
        for tm in TOP[:7]:
            pr(f"10 {tm} customer fills by {key[3:]}", bps(x.loc[tm], False)[["n", "nt_M", "edge", "sig", "net_m5", "net_mS", "net_k_mS"]])
    rn = cat(Rs, "rfq_nb")
    rn.index = rn.index.astype(str)
    pr("10r RFQs per session by notional: filled share, dealers quoting", pd.DataFrame({"n": rn.n, "filled_%": rn.filled / rn.n * 100,
                                                                                         "dealers_quoting": rn.dq / rn.n}))
    w = pd.concat([R["rfq_win"] for R in Rs]).reset_index()
    w.columns = ["team", "nb", "n"]
    w = (w.assign(team=w.team.astype(float).astype(int).astype(str), nb=w.nb.astype(str)).groupby(["team", "nb"]).n.sum() / n).unstack()
    w = w[[c for c in ["<400", "400-1.6k", "1.6k-6k", ">6k"] if c in w.columns]]
    pr("10w Customer orders won per session by notional, and share of all fills (%)", w.join(w.div(w.sum(), axis=1).mul(100).add_suffix("_%")).reindex(order))
    A = pd.concat([R["cust_acc"] for R in Rs]).groupby(level=0).sum()
    acc = pd.DataFrame({f"h{h}": A[f"agree{h}"] / A[f"nz{h}"] for h in (1, 2, 3, 4, 5, 6, 8, 10, 15)})
    mv = pd.DataFrame({f"mv{h}": A[f"mv{h}"] / A.n for h in (1, 2, 3, 4, 5, 6, 8, 10, 15)})
    pr("11 Customers ex post (100 sessions): share of RFQs whose side matched the fair move over h intervals, and mean move in the "
       "customer's direction (bps)", acc.join(mv).join(A.n.rename("rfqs")).sort_values("h6"), 3)

    # 12 events
    ev = pd.concat([R["events"].assign(s=R["session"]) for R in Rs])
    ev["right_side"] = np.sign(ev.pos_before) == np.sign(ev.jump_bps)
    g = ev.groupby("team")
    pr("12 Price events (landing = biggest close-to-close move in the window): mean |pos| / limit outside vs inside the window "
       "before landing, gain per event and per session, share on the right side", pd.DataFrame({
           "abs_out": g.abs_out.mean(), "abs_pre": g.abs_pre.mean(), "pos_before": g.pos_before.mean(), "gain_per_ev": g.gain.mean(),
           "gain_k_sess": g.gain.sum() / n / 1e3, "right_%": g.right_side.mean() * 100}).reindex(order), 3)
    print("\nchecks: median |settlement - last closing fair| bps", np.median([R["check_settle_vs_fc"] for R in Rs]).round(1),
          "| clean ticks per interval", np.median([R["ticks_per_interval"] for R in Rs]))
