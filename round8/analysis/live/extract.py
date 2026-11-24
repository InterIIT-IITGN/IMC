"""Per-session extraction of the organisers' live session logs (Rounds 6-7) into small summary tables.

    python round8/analysis/live/extract.py --round r7 --src /live/r7/unzipped/sessions --out /derived/r7 --sessions 1-100 --jobs 8
    python round8/analysis/live/extract.py --round r6 --src /live/r6/sessions.zip --out /derived/r6 ...   (reads the zip directly)

Each session gives one pickle {name: DataFrame} with per-team / per-customer / timing / position summaries; raw data never
leaves the session. PnL identity used everywhere (positions start at 0, settlement price S):

    PnL = sum_trades sgn*q*(S - p) - fees - penalties
    S - p = (ref - p)          "slip":  edge vs the screen (customers) or walk-the-book cost (exchange, <= 0)
          + (Fh - ref)         "prem":  fair minus screen = the outstanding impact (everyone's) at the fill
          + (S - Fh)           "alpha": the fair move from the fill to settlement

Fh (estimated fair) = ref * exp(-X), X = reconstructed outstanding log impact on the product: every exchange trade adds
sgn*q/k (k = liquidity) and it decays with the product's mean half-life (kit PRODUCT_SPECS). The hidden cap and the small
independent->formula spill-over are ignored (checked in the report: |S - Fh_end| vs |S - screen_end|).
"""
import argparse
import ast
import io
import math
import os
import pickle
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

ROSTER = {
    "r7": {"smart": ["VE4H", "XC0Y", "YW1W"], "dumb": ["GW3U", "VS9Y", "GN9K"], "horizon": 4},
    "r6": {"smart": ["UU9Y", "FR3J", "CJ2K"], "dumb": ["CE3M", "TJ3G", "TN8B"], "horizon": 5},
}
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
HS = (1, 2, 4, 5, 6, 10)
CAP_RANGE = {"r7": (0.002, 0.010), "r6": (0.002, 0.012), "r8": (0.003, 0.012)}   # (low, high), fitted by calib_cap.py          # markout horizons in intervals
TBUCKETS = [0, 0.1, 0.25, 0.5, 1.0, 2.0, 3.5, 99]   # seconds after the interval open


def load_specs(rnd):
    src = open(os.path.join(REPO, rnd, f"{rnd}_exchange.py")).read()
    tree = ast.parse(src)
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ("PRODUCT_SPECS", "PRODUCT_GROUPS"):
                out[name] = ast.literal_eval(node.value)
    return out["PRODUCT_SPECS"], out["PRODUCT_GROUPS"]


class Src:
    def __init__(self, path):
        self.path = path
        self.zip = zipfile.ZipFile(path) if path.endswith(".zip") else None

    def open(self, sess, name):
        if self.zip is not None:
            return io.BufferedReader(self.zip.open(f"sessions/session_{sess}/{name}"), 1 << 22)
        return open(os.path.join(self.path, f"session_{sess}", name), "rb")


def ctype_of(rnd):
    r = ROSTER[rnd]
    m = {c: "smart" for c in r["smart"]}
    m.update({c: "dumb" for c in r["dumb"]})
    return m


def extract(rnd, src_path, sess, out_dir):
    out_file = os.path.join(out_dir, f"session_{sess}.pkl")
    if os.path.exists(out_file):
        return sess, "cached"
    specs, groups = load_specs(rnd)
    src = Src(src_path)
    ctype = ctype_of(rnd)
    R = {}

    fp = pd.read_csv(src.open(sess, "final_pnl.csv"))
    sv = pd.read_csv(src.open(sess, "settlement_value.csv"))
    br = pd.read_csv(src.open(sess, "breaches.csv"))
    ev = pd.read_csv(src.open(sess, "events_public.csv"))
    rfq = pd.read_csv(src.open(sess, "rfq.csv"))
    prods = list(sv.drop_duplicates("product_id").product_id)
    P = len(prods)
    pidx = {p: i for i, p in enumerate(prods)}
    S = sv.drop_duplicates("product_id").set_index("product_id").settlement_price.reindex(prods).to_numpy()
    last_px = sv.drop_duplicates("product_id").set_index("product_id").last_exchange_price.reindex(prods).to_numpy()
    kk = np.array([specs[p]["liquidity"] for p in prods], float)
    # live impact caps (calib_cap.py): interpolated on log k over the kit's products between CAP_RANGE[round]
    lks = np.log([s_["liquidity"] for s_ in specs.values()])
    clo, chi = CAP_RANGE[rnd]
    capv = chi * (clo / chi) ** ((np.log(kk) - lks.min()) / (lks.max() - lks.min()))
    hl = np.array([specs[p]["impact_half_life"] for p in prods], float)
    lim_end = np.array([specs[p]["max_long"] for p in prods], float)
    lim_int = np.array([specs[p]["interval_max_long"] for p in prods], float)
    mrisk = np.array([specs[p].get("max_risk") or np.inf for p in prods], float)
    indep = np.array([r == "LAST_PRICE" for r in sv.drop_duplicates("product_id").set_index("product_id")
                      .settlement_rule.reindex(prods)])

    t = pd.read_csv(src.open(sess, "trades.csv"),
                    usecols=["team", "trade_no", "time_utc", "interval_id", "price_version", "counterparty", "order_id",
                             "customer_id", "product_id", "side", "quantity", "price", "fee", "reference_price",
                             "position_after", "cash_after"])
    ts = pd.to_datetime(t.time_utc, format="ISO8601").astype("int64").to_numpy() / 1e9
    t0 = ts.min()
    t["ts"] = ts - t0
    t.drop(columns="time_utc", inplace=True)
    t["pi"] = t.product_id.map(pidx).astype(np.int32)
    t["sgn"] = np.where(t.side.to_numpy() == "BUY", 1.0, -1.0)
    t["ex"] = (t.counterparty.to_numpy() == "exchange")
    q = t.quantity.to_numpy()
    sgn = t.sgn.to_numpy()
    pi = t.pi.to_numpy()
    ex = t.ex.to_numpy()

    # interval boundaries: interval i opens when interval i-1's customer fills land (RFQs resolve at the close)
    NI = int(t.interval_id.max())
    cust_t = t[~t.ex].groupby("interval_id").ts.min()
    ex_first = t[t.ex].groupby("interval_id").ts.min()
    close = np.full(NI + 2, np.nan)        # close[i] = end time of interval i
    for i in range(1, NI + 1):
        if i in cust_t.index:
            close[i] = cust_t[i]
    # intervals without customers: interpolate on the 5 s grid
    s_close = pd.Series(close[1:NI + 1], index=np.arange(1, NI + 1)).interpolate(limit_direction="both")
    close[1:NI + 1] = s_close.to_numpy()
    close[0] = 0.0
    close[NI + 1] = close[NI] + 5.0
    opn = np.empty(NI + 2)
    opn[1:] = close[:-1]
    opn[1] = 0.0

    # ---- impact reconstruction (sequential per product) ----
    order = np.lexsort((t.price_version.to_numpy(), ts, pi))
    lam = math.log(2.0) / hl
    Xb = np.zeros(len(t))
    ev_t = [[] for _ in range(P)]
    ev_x = [[] for _ in range(P)]
    ts_l = t.ts.to_numpy()
    o_pi = pi[order].tolist()
    o_ts = ts_l[order].tolist()
    o_a = (np.where(ex, sgn * q, 0.0)[order] / kk[pi[order]]).tolist()
    lam_l = lam.tolist()
    cap_l = capv.tolist()
    xb_o = [0.0] * len(order)
    cur_p = -1
    X = 0.0
    tp = 0.0
    for n in range(len(order)):
        p = o_pi[n]
        if p != cur_p:
            cur_p, X, tp = p, 0.0, 0.0
        tn = o_ts[n]
        if tn > tp:
            X *= math.exp(-lam_l[p] * (tn - tp))
            tp = tn
        c_ = cap_l[p]
        if X > c_:
            X = c_
        elif X < -c_:
            X = -c_
        xb_o[n] = X
        a = o_a[n]
        if a != 0.0:
            X += a
            ev_t[p].append(tn)
            ev_x[p].append(X)
    Xb[order] = xb_o
    ref = t.reference_price.to_numpy()
    Fh = ref * np.exp(-Xb)
    t["Fh"] = Fh

    # outstanding impact at every interval close, per product
    Xc = np.zeros((NI + 1, P))
    for p in range(P):
        if not ev_t[p]:
            continue
        et = np.asarray(ev_t[p])
        exx = np.asarray(ev_x[p])
        j = np.searchsorted(et, close[1:NI + 1], side="right") - 1
        ok = j >= 0
        dt = close[1:NI + 1] - np.where(ok, et[np.maximum(j, 0)], 0)
        Xc[1:, p] = np.clip(np.where(ok, exx[np.maximum(j, 0)] * np.exp(-lam[p] * dt), 0.0), -capv[p], capv[p])

    # screen at each interval close: last published row of the interval
    xp = pd.read_csv(src.open(sess, "exchange_prices.csv"))
    last = xp.groupby("interval_id").tail(1).set_index("interval_id")[prods].reindex(range(1, NI + 1)).ffill().bfill()
    first = xp.groupby("interval_id").head(1).set_index("interval_id")[prods].reindex(range(1, NI + 1)).ffill().bfill()
    del xp
    scr_c = np.vstack([first.to_numpy()[:1], last.to_numpy()])   # row 0 = session open, row i = close of interval i
    F = scr_c * np.exp(-Xc)            # estimated fair at every close (row 0: open)
    F_ext = np.vstack([F, np.tile(S, (max(HS) + 2, 1))])   # beyond the close -> settlement

    # ---- per-trade decomposition ----
    t["slip"] = sgn * q * (ref - t.price.to_numpy())
    t["prem"] = sgn * q * (Fh - ref)
    t["alpha"] = sgn * q * (S[pi] - Fh)
    t["notional_"] = q * t.price.to_numpy()
    iid = t.interval_id.to_numpy()
    for h in HS:
        # exchange trade inside interval i -> fair at close of i+h-1 (h intervals of clock incl. the rest of i);
        # customer fill at the close of i -> fair at close of i+h
        row = np.where(ex, iid + h - 1, iid + h)
        row = np.minimum(row, F_ext.shape[0] - 1)
        t[f"m{h}"] = sgn * q * (F_ext[row, pi] - Fh)
    # mark-to-settlement from the start of the interval (fair at the previous close) - shows timing within interval
    t["dt_open"] = ts_l - opn[iid]

    teams = fp[["team", "dealer_id", "pnl", "cash", "fees_paid", "penalties_paid", "customer_trades", "exchange_trades",
                "customer_notional", "exchange_notional", "timeouts", "bot_stopped", "rank"]].copy()
    teams["session"] = sess
    # per team: decomposition by counterparty
    agg = {"quantity": "sum", "notional_": "sum", "fee": "sum", "slip": "sum", "prem": "sum", "alpha": "sum",
           **{f"m{h}": "sum" for h in HS}, "trade_no": "size"}
    g = t.groupby(["team", "ex"]).agg(agg).rename(columns={"trade_no": "n", "quantity": "units", "notional_": "notional"})
    g = g.unstack("ex")
    g.columns = [f"{'ex' if e else 'cu'}_{c}" for c, e in g.columns]
    teams = teams.merge(g, left_on="team", right_index=True, how="left").fillna({c: 0 for c in g.columns})
    teams["check"] = (teams.ex_slip + teams.ex_prem + teams.ex_alpha + teams.cu_slip + teams.cu_prem + teams.cu_alpha
                      - teams.fees_paid - teams.penalties_paid - teams.pnl)
    # signed customer PnL with fair-split vs where position went
    R["teams"] = teams

    # ---- customer flow by customer and team ----
    c = t[~t.ex].copy()
    c["ctype"] = c.customer_id.map(ctype).fillna("normal")
    c["qbin"] = c.quantity.astype(int)
    R["cust_team"] = c.groupby(["team", "customer_id", "ctype"]).agg(
        n=("trade_no", "size"), units=("quantity", "sum"), notional=("notional_", "sum"), slip=("slip", "sum"),
        prem=("prem", "sum"), alpha=("alpha", "sum"), **{f"m{h}": (f"m{h}", "sum") for h in HS}).reset_index()
    R["cust_team"]["session"] = sess
    # winners' edge distribution vs fair, in bps of fair (dealer's view), by customer and size
    c["edge_bps"] = (c.slip + c.prem) / (c.quantity * c.Fh) * 1e4
    c["edge_scr_bps"] = c.slip / (c.quantity * c.reference_price) * 1e4
    R["win_edges"] = c[["team", "customer_id", "ctype", "qbin", "product_id", "interval_id", "sgn", "edge_bps",
                        "edge_scr_bps", "Fh"]].assign(session=sess, indep=indep[c.pi.to_numpy()])
    # RFQs
    rfq["ctype"] = rfq.customer_id.map(ctype).fillna("normal")
    R["rfq"] = rfq.groupby(["customer_id", "ctype", "quantity"]).agg(
        n=("order_id", "size"), filled=("status", lambda s: (s == "filled").sum()),
        dq=("dealers_quoting", "mean"), dq0=("dealers_quoting", lambda s: (s == 0).sum())).reset_index().assign(session=sess)
    R["rfq_count"] = rfq.groupby("interval_id").size().describe().to_dict()

    # ---- exchange: timing, sizes, impact paid, alpha by time bucket ----
    e = t[t.ex].copy()
    e["tb"] = pd.cut(e.dt_open, TBUCKETS, labels=False, right=False)
    R["ex_tb"] = e.groupby(["team", "tb"]).agg(n=("trade_no", "size"), units=("quantity", "sum"),
                                               notional=("notional_", "sum"), slip=("slip", "sum"), prem=("prem", "sum"),
                                               alpha=("alpha", "sum"), m1=("m1", "sum"), m4=("m4", "sum"),
                                               m6=("m6", "sum")).reset_index().assign(session=sess)
    fst = e.groupby(["interval_id", "team"]).dt_open.min().reset_index()
    fst["rank"] = fst.groupby("interval_id").dt_open.rank(method="first")
    fst["lag"] = fst.dt_open - fst.groupby("interval_id").dt_open.transform("min")
    R["first"] = fst.groupby("team").agg(n_int=("interval_id", "size"), t_first_p50=("dt_open", "median"),
                                         lag_p50=("lag", "median"), first_share=("rank", lambda r: (r == 1).mean()),
                                         top3_share=("rank", lambda r: (r <= 3).mean()),
                                         rank_mean=("rank", "mean")).reset_index().assign(session=sess)
    # impact premium paid by arrival rank in the interval (per team-interval first order)
    e = e.merge(fst[["interval_id", "team", "rank"]], on=["interval_id", "team"], how="left")
    R["ex_rank"] = e.groupby(["team", "rank"]).agg(units=("quantity", "sum"), notional=("notional_", "sum"),
                                                   prem=("prem", "sum"), alpha=("alpha", "sum"),
                                                   slip=("slip", "sum")).reset_index().assign(session=sess)
    # sizes / limit prices: order size distribution and products per interval
    R["ex_size"] = e.groupby("team").agg(q_mean=("quantity", "mean"), q_p90=("quantity", lambda x: x.quantile(0.9)),
                                         slip_bps=("slip", lambda s: 0), ).reset_index()
    e["slip_bps"] = -e.slip / e.notional_ * 1e4
    e["pred_bps"] = (np.exp((e.quantity + 1) / (2 * kk[e.pi.to_numpy()])) - 1) * 1e4
    R["ex_size"] = e.groupby("team").agg(q_mean=("quantity", "mean"), q_p90=("quantity", lambda x: x.quantile(0.9)),
                                         slip_bps=("slip_bps", "mean"), pred_bps=("pred_bps", "mean"),
                                         per_int=("trade_no", "size"),
                                         prods=("pi", "nunique")).reset_index().assign(session=sess)
    R["ex_size"]["per_int"] /= NI
    # indep vs formula split
    e["indep"] = indep[e.pi.to_numpy()]
    R["ex_kind"] = e.groupby(["team", "indep"]).agg(units=("quantity", "sum"), notional=("notional_", "sum"),
                                                    slip=("slip", "sum"), prem=("prem", "sum"), alpha=("alpha", "sum"),
                                                    fee=("fee", "sum"), m1=("m1", "sum"), m4=("m4", "sum")).reset_index().assign(session=sess)
    # by phase of session
    t["phase"] = pd.cut(t.interval_id, [0, 50, 100, 200, 300, 380, 390, 395, 398, 400], labels=False)
    R["phase"] = t.groupby(["team", "ex", "phase"]).agg(units=("quantity", "sum"), slip=("slip", "sum"),
                                                         prem=("prem", "sum"), alpha=("alpha", "sum"),
                                                         fee=("fee", "sum")).reset_index().assign(session=sess)

    # ---- positions at every close, equity path on the estimated fair ----
    tm = sorted(teams.team.tolist())
    tix = {x: i for i, x in enumerate(tm)}
    T = len(tm)
    t["ti"] = t.team.map(tix)
    lastpos = t.sort_values(["ts", "trade_no"]).groupby(["ti", "interval_id", "pi"]).position_after.last()
    pos = np.full((T, NI + 1, P), np.nan)
    pos[:, 0, :] = 0.0
    li = lastpos.index
    pos[li.get_level_values(0), li.get_level_values(1), li.get_level_values(2)] = lastpos.to_numpy()
    # forward fill along intervals
    for i in range(1, NI + 1):
        m = np.isnan(pos[:, i, :])
        pos[:, i, :][m] = pos[:, i - 1, :][m]
    lastcash = t.sort_values(["ts", "trade_no"]).groupby(["ti", "interval_id"]).cash_after.last()
    cash = np.full((T, NI + 1), np.nan)
    cash[:, 0] = 100000.0
    cash[lastcash.index.get_level_values(0), lastcash.index.get_level_values(1)] = lastcash.to_numpy()
    cash = pd.DataFrame(cash.T).ffill().to_numpy().T
    eq = cash + np.einsum("tip,ip->ti", pos, F)          # equity at every close on the estimated fair
    pen = teams.set_index("team").penalties_paid.reindex(tm).to_numpy()
    eq_settle = cash[:, -1] + pos[:, -1, :] @ S
    gross_u = np.abs(pos).sum(axis=2)
    gross_n = np.einsum("tip,ip->ti", np.abs(pos), F)
    frac_end = (np.abs(pos) >= 0.9 * lim_end).mean(axis=2)
    frac_int = (np.abs(pos) >= 0.9 * lim_int).mean(axis=2)
    frac_mr = (np.abs(pos) >= 0.9 * mrisk).mean(axis=2)
    pos_rows = []
    for ti_, team in enumerate(tm):
        pos_rows.append(dict(team=team, session=sess,
                             gross_units_mean=gross_u[ti_, 1:].mean(), gross_notional_mean=gross_n[ti_, 1:].mean(),
                             gross_units_end=gross_u[ti_, -1], gross_notional_end=gross_n[ti_, -1],
                             gross_notional_m10=gross_n[ti_, -11],
                             at_end_lim_mean=frac_end[ti_, 1:].mean(), at_end_lim_final=frac_end[ti_, -1],
                             at_int_lim_mean=frac_int[ti_, 1:].mean(), at_mrisk_mean=frac_mr[ti_, 1:].mean(),
                             indep_gross_mean=np.abs(pos[ti_, 1:, :][:, indep]).sum(axis=1).mean(),
                             formula_gross_mean=np.abs(pos[ti_, 1:, :][:, ~indep]).sum(axis=1).mean(),
                             settle_gap=float(pos[ti_, -1, :] @ (S - last_px)),
                             eq_err=float(eq_settle[ti_] - 100000 - teams.set_index("team").pnl[team])))
    R["pos"] = pd.DataFrame(pos_rows)
    # equity path (PnL on estimated fair at each close) - kept per team, per interval
    R["eq"] = pd.DataFrame(eq - 100000.0, index=tm)
    R["gross_n"] = pd.DataFrame(gross_n, index=tm)

    # ---- group positions ----
    gw = np.zeros((len(groups), P))
    for gi, grp in enumerate(groups):
        for p, w in grp["weights"].items():
            gw[gi, pidx[p]] = w
    glim = np.array([grp["limit"] for grp in groups], float)
    gpos = np.abs(np.einsum("tip,gp->tig", pos, gw))
    R["groups"] = pd.DataFrame(dict(team=tm, session=sess, g_at_lim=(gpos[:, 1:, :] >= 0.9 * glim).mean(axis=(1, 2)),
                                    g_over_end=(gpos[:, -1, :] > glim).sum(axis=1)))

    # ---- fair-estimate check ----
    R["fair_check"] = dict(session=sess, err_fair=float(np.mean(np.abs(S - F[-1]) / S)) * 1e4,
                           err_screen=float(np.mean(np.abs(S - scr_c[-1]) / S)) * 1e4,
                           err_fair_indep=float(np.mean(np.abs(S - F[-1])[indep] / S[indep])) * 1e4,
                           err_screen_indep=float(np.mean(np.abs(S - scr_c[-1])[indep] / S[indep])) * 1e4,
                           impact_bps_mean=float(np.mean(np.abs(Xc[1:]))) * 1e4)
    # outstanding impact at closes, by interval (mean |X| over products) -> how crowded the screen is
    R["impact_path"] = np.abs(Xc[1:]).mean(axis=1) * 1e4

    # ---- signal: smart-minus-dumb customer flow vs fair move; team exchange trading vs that signal ----
    r = rfq.copy()
    r["w"] = r.ctype.map({"smart": 1.0, "dumb": -1.0, "normal": 0.0})
    r["sg"] = np.where(r.customer_side == "BUY", 1.0, -1.0) * r.w * r.quantity
    sig = np.zeros((NI + 2, P))
    np.add.at(sig, (r.interval_id.to_numpy(), r.product_id.map(pidx).to_numpy()), r.sg.to_numpy())
    # team net exchange units per interval/product
    net = np.zeros((T, NI + 2, P))
    np.add.at(net, (e.team.map(tix).to_numpy(), e.interval_id.to_numpy(), e.pi.to_numpy()),
              (e.sgn * e.quantity).to_numpy())
    # correlation of a team's net exchange trading in interval i+1 with the signal from interval i's RFQs
    s_prev = sig[1:NI, :].ravel()
    corr = []
    for ti_, team in enumerate(tm):
        y = net[ti_, 2:NI + 1, :].ravel()
        cc = np.corrcoef(s_prev, y)[0, 1] if y.std() > 0 else np.nan
        corr.append(dict(team=team, session=sess, corr_sig_next=cc, ex_units=np.abs(net[ti_]).sum()))
    R["sigcorr"] = pd.DataFrame(corr)
    R["events"] = ev.assign(session=sess)
    R["breaches"] = br
    R["meta"] = dict(session=sess, NI=NI, n_trades=len(t), n_rfq=len(rfq), t_end=float(ts_l.max()),
                     close_p50=float(np.median(np.diff(close[1:NI + 1]))), teams=tm)
    with open(out_file + ".tmp", "wb") as fh:
        pickle.dump(R, fh, protocol=4)
    os.replace(out_file + ".tmp", out_file)
    return sess, "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", default="r7")
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sessions", default="1-100")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.sessions.split("-")) if "-" in a.sessions else (int(a.sessions),) * 2
    os.makedirs(a.out, exist_ok=True)
    sess = list(range(lo, hi + 1))
    if a.jobs <= 1:
        for s in sess:
            print(extract(a.round, a.src, s, a.out), flush=True)
        return
    with ProcessPoolExecutor(a.jobs) as pool:
        futs = {pool.submit(extract, a.round, a.src, s, a.out): s for s in sess}
        for f in futs:
            try:
                print(f.result(), flush=True)
            except Exception as exc:
                print("FAIL", futs[f], repr(exc), flush=True)


if __name__ == "__main__":
    main()
