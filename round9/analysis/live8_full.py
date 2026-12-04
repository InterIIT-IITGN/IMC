"""How the R8 leaders earn: all 100 live sessions, read straight from the organisers' sessions.zip (nothing unzipped).

    python round9/analysis/live8_full.py extract ZIP OUTDIR S [S ...]    # one pickle of per-team aggregates per session
    python round9/analysis/live8_full.py report OUTDIR                   # the tables (round9/results/live8_full.txt)

Fair F at every fill = the screen without the outstanding dealer impact, rebuilt from every team's exchange fills (kit
half-lives, cap 0.2-1.0 % by liquidity), as round9/analysis/live8.py. Signed values are the dealer's side (+ = good for
the dealer), in currency; the report turns them into bps of notional.

Per trade: edge = q (F - price) = slip (vs screen) + prem (impact paid, -, or faded, +); markouts q (F(t + h) - F) at
0.5 / 1 / 2 / 5 s (later exchange fills of the product) and at the close of the interval + 0 / 1 / 2 / 5 / 10 / 25 / 50
intervals and settlement; sig = our ex-ante RFQ signal (R8 submitted bot's roster) in the trade's direction; imp =
outstanding impact in the trade's direction (+ = chasing a push, - = fading it).
Per team: FIFO lot matching (holding time of every unit and its PnL), PnL = trading (vs the interval's closing fair) +
holding (positions between interval closes) + settlement, reaction lag per price version, order slicing, positions
(limit use, persistence, correlation with later moves), price events, customers won.
"""
import gc
import math
import pickle
import sys
import time
import zipfile
from collections import deque
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from r8.r8_exchange import PRODUCT_SPECS as SP  # noqa: E402

NI, H = 400, 6
IDS = list(SP)
IX = {p: i for i, p in enumerate(IDS)}
LIM = np.array([float(SP[p]["interval_max_long"]) for p in IDS])
SLIM = np.array([float(SP[p]["max_long"]) for p in IDS])
KL = np.array([float(SP[p]["liquidity"]) for p in IDS])
HL = np.array([float(SP[p]["impact_half_life"]) for p in IDS])
LK = np.log(KL)
CAP = 0.010 * (0.002 / 0.010) ** ((LK - LK.min()) / (LK.max() - LK.min()))
SMART = {"EL5P", "WL2X", "HL4I"}
DUMB = {"FI8G", "MH8G", "WC5L"}
SEC = (0.5, 1.0, 2.0, 5.0)
INT = (0, 1, 2, 5, 10, 25, 50)
TB = [-1e9, 0.1, 0.25, 0.5, 1, 2, 3, 4.5, 1e9]
HB = [0, 1, 5, 25, 125, 500, 1000, 1e12]                         # holding time, seconds (5 s an interval)
HBL = ["<1s", "1-5s", "5-25s", "25-125s", "125-500s", "500-1000s", ">1000s"]
VAL = ["nt", "qa", "edge", "slip", "prem", "fee", "sig", "imp"] + [f"s{h:g}" for h in SEC] + [f"m{h}" for h in INT] + ["mS"]


def rd(z, s, f, **kw):
    with z.open(f"sessions/session_{s}/{f}") as h:
        return pd.read_csv(h, **kw)


def rules():
    import importlib.util
    sp = importlib.util.spec_from_file_location("r8bot", ROOT / "round8/strategies/raj_r8_v3.py")
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    legs = [p for p in IDS if p not in m.RULES]
    col = {p: j for j, p in enumerate(legs)}
    memo = {}

    def ex(p):
        if p not in memo:
            r = np.zeros(len(legs))
            if p in m.RULES:
                for q, w in m.RULES[p].items():
                    r = r + w * ex(q)
            else:
                r[col[p]] = 1.0
            memo[p] = r
        return memo[p]
    W = np.array([ex(p) for p in IDS])
    var = np.array([(m.VOL_BPS.get(p, 105.0) / 1e4) ** 2 for p in legs])
    return W, np.array([IX[p] for p in legs]), var, m.ROSTER, set(m.RULES)


def signal(rf, fc, B):
    """Our ex-ante expected log move from the open of each interval (that interval's RFQs included), 300 x 400."""
    W, li, var, ro, _ = B
    pi = rf.product_id.map(IX).to_numpy()
    sd = np.where(rf.customer_side == "BUY", 1.0, -1.0)
    x = rf.customer_id.map(ro).fillna(0.5).to_numpy()
    k = rf.interval_id.to_numpy()
    A = np.zeros((NI + 2, len(li)))
    al = np.zeros((300, NI))
    for kk in range(1, NI + 1):
        f = fc[:, max(kk - 2, 0)]
        beta = W * f[li][None, :] / np.maximum(f, 1e-9)[:, None]
        vp = (beta ** 2) @ var
        j = np.nonzero(k == kk)[0]
        if len(j):
            p = pi[j]
            amp = (2 * x[j] - 1) * sd[j] * math.sqrt(2 / math.pi) * np.sqrt(H * vp[p])
            A[kk] = (beta[p] * (amp / vp[p])[:, None]).sum(0) * var
        m = sum(A[kk - a] * (H - a) / H for a in range(H) if kk - a >= 1)
        al[:, kk - 1] = beta @ m
    return al


def agg(x, keys):
    g = x.groupby(keys, observed=True)
    return g[VAL].sum().assign(n=g.size())


def fifo(t):
    """Match every unit FIFO within (team, product). Rows: team, open kind, close kind, seconds held, units, PnL ex fees."""
    out = {"team": [], "ok": [], "ck": [], "dt": [], "q": [], "pnl": []}
    tend = float(t.ts.max()) + 2.5
    for (tm, p), ix in t.groupby(["team", "pi"], observed=True, sort=False).indices.items():
        lots = deque()                                           # [signed units left, price, ts, kind]
        ts, px, q, kd = (t.ts.to_numpy()[ix], t.price.to_numpy()[ix], (t.sg * t.quantity).to_numpy()[ix], t.ex.to_numpy()[ix])
        o = np.argsort(ts, kind="stable")
        for i in o.tolist():
            a, pr, tt, k = q[i], px[i], ts[i], kd[i]
            while a != 0 and lots and (lots[0][0] > 0) != (a > 0):
                lot = lots[0]
                m = min(abs(a), abs(lot[0]))
                sgn = 1.0 if lot[0] > 0 else -1.0
                out["team"].append(tm); out["ok"].append(lot[3]); out["ck"].append(k); out["dt"].append(tt - lot[2])
                out["q"].append(m); out["pnl"].append(sgn * m * (pr - lot[1]))
                lot[0] -= sgn * m
                a += sgn * m
                if lot[0] == 0:
                    lots.popleft()
            if a != 0:
                lots.append([a, pr, tt, k])
        S = t.S.to_numpy()[ix[0]]
        for lot in lots:                                         # held to settlement
            sgn = 1.0 if lot[0] > 0 else -1.0
            out["team"].append(tm); out["ok"].append(lot[3]); out["ck"].append(2); out["dt"].append(tend - lot[2])
            out["q"].append(abs(lot[0])); out["pnl"].append(sgn * abs(lot[0]) * (S - lot[1]))
    f = pd.DataFrame(out)
    f["ok"] = np.where(f.ok == 1, "ex", "cu")
    f["ck"] = np.select([f.ck == 1, f.ck == 0], ["ex", "cu"], "settle")
    f["hb"] = pd.cut(f.dt, HB, labels=HBL, right=False)
    g = f.groupby(["team", "hb", "ok", "ck"], observed=True)
    return g[["q", "pnl"]].sum().assign(n=g.size())


def extract(zp, od, s, B):
    t0 = time.time()
    z = zipfile.ZipFile(zp)
    cols = ["team", "time_utc", "interval_id", "price_version", "counterparty", "customer_id", "product_id", "side", "quantity",
            "price", "fee", "reference_price", "position_after", "action_id"]
    t = rd(z, s, "trades.csv", usecols=cols, dtype={"team": str, "counterparty": "category", "customer_id": "category",
                                                      "product_id": "category", "side": "category", "quantity": "float64"})
    ts = pd.to_datetime(t.pop("time_utc"), format="ISO8601", utc=True)
    t["ts"] = ((ts - ts.min()) / pd.Timedelta(seconds=1)).to_numpy()
    del ts
    t["team"] = t.team.astype("category")
    t["pi"] = t.product_id.astype(str).map(IX).to_numpy()
    t["sg"] = np.where(t.side == "BUY", 1.0, -1.0)
    t["ex"] = (t.counterparty == "exchange").to_numpy()
    t = t.sort_values(["ts"], kind="stable").reset_index(drop=True)
    sv = rd(z, s, "settlement_value.csv").drop_duplicates("product_id").set_index("product_id")
    Sv = sv.settlement_price.reindex(IDS).to_numpy()
    t["S"] = Sv[t.pi.to_numpy()]
    # impact outstanding before each fill (X) and after it (XP): every team's exchange fills, kit half-lives, cap by liquidity
    tsa, a, ex, pia = t.ts.to_numpy(), (t.sg * t.quantity).to_numpy(), t.ex.to_numpy(), t.pi.to_numpy()
    X = np.zeros(len(t))
    for p, ix in t.groupby("pi").indices.items():
        k, lam, cap = KL[p], math.log(2) / HL[p], CAP[p]
        x = tp = 0.0
        xs = X[ix]
        for j, (tt, aj, e) in enumerate(zip(tsa[ix].tolist(), a[ix].tolist(), ex[ix].tolist())):
            if tt > tp:
                x *= math.exp(-lam * (tt - tp))
                tp = tt
            xs[j] = x
            if e:
                x = min(cap, max(-cap, x + aj / k))
        X[ix] = xs
    t["X"] = X
    t["F"] = t.reference_price * np.exp(-X)
    q = t.sg * t.quantity
    t["qa"] = t.quantity
    t["nt"] = t.quantity * t.price
    t["slip"] = q * (t.reference_price - t.price)
    t["prem"] = q * (t.F - t.reference_price)
    t["edge"] = t.slip + t.prem
    t["mS"] = q * (t.S - t.F)
    t["imp"] = t.sg * t.X * t.nt
    t.loc[~t.ex, "fee"] = t.loc[~t.ex, "fee"].fillna(0.0)
    # interval open (first fill of the interval) and closing fair per product (last exchange fill's F, filled forward)
    e = t[t.ex]
    opn = e.groupby("interval_id").ts.min()
    t["dt"] = t.ts - t.interval_id.map(opn).to_numpy()
    fc = e.groupby(["pi", "interval_id"]).F.last().unstack().reindex(index=range(300), columns=range(1, NI + 1))
    fc = fc.ffill(axis=1).bfill(axis=1)
    fc = fc.fillna(pd.Series(Sv)).to_numpy() if fc.isna().any().any() else fc.to_numpy()
    kk = np.clip(t.interval_id.to_numpy().astype(int) - 1, 0, NI - 1)
    for h in INT:
        t[f"m{h}"] = q * (fc[pia, np.minimum(kk + h, NI - 1)] - t.F)
    # seconds markouts on later exchange fills of the same product
    for h in SEC:
        t[f"s{h:g}"] = 0.0
    for p, ix in e.groupby("pi").indices.items():
        ets, eF = e.ts.to_numpy()[ix], e.F.to_numpy()[ix]
        jx = np.nonzero(pia == p)[0]
        for h in SEC:
            j = np.searchsorted(ets, tsa[jx] + h, side="right") - 1
            t.loc[jx, f"s{h:g}"] = (q.to_numpy()[jx] * (eF[np.maximum(j, 0)] - t.F.to_numpy()[jx]))
    # ex-ante signal
    rf = rd(z, s, "rfq.csv")
    al = signal(rf, fc, B)
    t["sig"] = t.sg * al[pia, kk] * t.nt
    R = {"session": s}
    # ---- trades: exchange and customer, many cuts
    t["tb"] = pd.cut(t.dt, TB, labels=["<0.1", "<0.25", "<0.5", "<1", "<2", "<3", "<4.5", ">=4.5"])
    t["ph"] = pd.cut(t.interval_id, [0, 20, 100, 200, 300, 380, 395, 400], labels=["1-20", "21-100", "101-200", "201-300",
                                                                                    "301-380", "381-395", "396-400"])
    pos0 = t.position_after - t.sg * t.quantity
    t["ac"] = np.where(pos0 * t.sg >= 0, "add", "cut")
    t["lim"] = pd.cut((t.position_after.abs() / SLIM[pia]), [-1, 0.5, 0.9, 1.0001, 99], labels=["<50%", "50-90%", "90-100%", ">lim"])
    t["fm"] = np.where(np.isin(pia, [IX[p] for p in B[4]]), "formula", "leg")
    ib = lambda v: pd.cut(v, [-1e9, -30, -10, -3, 3, 10, 30, 1e9], labels=["<-30", "-30..-10", "-10..-3", "-3..3", "3..10", "10..30", ">30"])
    t["impb"] = ib(t.sg * t.X * 1e4)
    t["sigb"] = ib(t.sg * al[pia, kk] * 1e4)
    t["qb"] = pd.cut(t.quantity, [0, 1, 2, 4, 8, 16, 1e9], labels=["1", "2", "3-4", "5-8", "9-16", "17+"])
    ex_, cu_ = t[t.ex], t[~t.ex].copy()
    for k_ in ("team", "tb", "ph", "ac", "lim", "fm", "impb", "sigb", "qb"):
        R["ex_" + k_] = agg(ex_, "team" if k_ == "team" else ["team", k_])
    R["ex_tb_sigb"] = agg(ex_, ["team", "tb", "sigb"])
    R["ex_tb_impb"] = agg(ex_, ["team", "tb", "impb"])
    cu_["nb"] = pd.cut(cu_.nt, [0, 400, 1600, 6000, 1e12], labels=["<400", "400-1.6k", "1.6k-6k", ">6k"])
    c = cu_.customer_id.astype(str)
    cu_["ct"] = np.where(c.isin(SMART), "smart", np.where(c.isin(DUMB), "dumb", "norm"))
    for k_ in ("team", "nb", "ct", "sigb", "ph", "ac", "lim"):
        R["cu_" + k_] = agg(cu_, "team" if k_ == "team" else ["team", k_])
    R["cu_nb_sigb"] = agg(cu_, ["team", "nb", "sigb"])
    # ---- reaction: every exchange fill bumps the price version, so find the clean ticks (versions where many products move at
    # once) and measure each team's first fill after each tick against the first fill of anyone after it
    ep = rd(z, s, "exchange_prices.csv", dtype=np.float32)
    pv = ep.price_version.to_numpy().astype(np.int64)
    nchg = np.r_[300, (np.diff(ep[IDS].to_numpy(), axis=0) != 0).sum(axis=1)]
    tick = pv[nchg >= 250]
    R["ticks_per_interval"] = len(tick) / NI
    del ep
    ex_ = ex_.assign(epoch=tick[np.maximum(np.searchsorted(tick, ex_.price_version.to_numpy(), side="right") - 1, 0)])
    v0 = ex_.groupby("epoch").ts.min()
    f1 = ex_.groupby(["team", "epoch"], observed=True).ts.min().reset_index()
    f1["lag"] = f1.ts - f1.epoch.map(v0).to_numpy()
    fx = ex_.assign(lag=ex_.ts - ex_.epoch.map(v0).to_numpy())
    fx["lb"] = pd.cut(fx.lag * 1e3, [-1, 0.5, 2, 5, 10, 25, 50, 100, 250, 1e9],
                      labels=["<=0.5ms", "<2ms", "<5ms", "<10ms", "<25ms", "<50ms", "<100ms", "<250ms", ">=250ms"])
    R["ex_lagb"] = agg(fx, ["team", "lb"])                     # every fill by its delay after the tick's first fill
    del fx
    f1["lb"] = pd.cut(f1.lag * 1e3, [-1, 0.5, 2, 5, 10, 25, 50, 100, 250, 1e9],
                      labels=["<=0.5ms", "<2ms", "<5ms", "<10ms", "<25ms", "<50ms", "<100ms", "<250ms", ">=250ms"])
    R["lag"] = f1.groupby(["team", "lb"], observed=True).size()
    R["lag_q"] = f1.groupby("team", observed=True).lag.quantile([0.1, 0.5, 0.9]).unstack()
    R["nver"] = len(v0)
    R["first_tick"] = f1.assign(fst=f1.lag <= 0).groupby("team", observed=True).fst.agg(["sum", "size"])
    # first mover per (product, interval): who trades first on the new interval, and how it pays
    fe = ex_.sort_values("ts").groupby(["pi", "interval_id"]).head(1)
    R["first"] = agg(fe, "team")
    # ---- orders: fills of one order share the action id's batch and product
    ex2 = ex_[["team", "interval_id", "pi", "quantity", "action_id", "ts"]].copy()
    ex2["batch"] = ex2.action_id.str.rpartition(":")[0]
    oq = ex2.groupby(["team", "batch", "pi"], observed=True).agg(q=("quantity", "sum"), k=("interval_id", "first"))
    oq["qb"] = pd.cut(oq.q, [0, 1, 2, 4, 8, 16, 32, 1e9], labels=["1", "2", "3-4", "5-8", "9-16", "17-32", "33+"])
    R["orders_qb"] = oq.groupby(["team", "qb"], observed=True).q.agg(["size", "sum"])
    bt = ex2.groupby(["team", "batch"], observed=True).agg(k=("interval_id", "first"), np_=("pi", "nunique"))
    R["batches"] = bt.groupby("team", observed=True).agg(n=("k", "size"), prods=("np_", "mean"))
    del ex2, oq, bt
    # ---- positions at interval closes: trading vs holding PnL, limit use, persistence, correlation with later moves
    ls = t.groupby(["team", "pi", "interval_id"], observed=True).position_after.last()
    lf = np.log(fc)
    POS, EV = [], []
    evs = rd(z, s, "events_public.csv")
    for tm, zz in ls.groupby(level=0, observed=True):
        P = zz.droplevel(0).unstack().reindex(index=range(300), columns=range(1, NI + 1)).ffill(axis=1).fillna(0.0).to_numpy()
        hold = (P[:, :-1] * np.diff(fc, axis=1)).sum()
        sett = (P[:, -1] * (Sv - fc[:, -1])).sum()
        x = t[t.team == tm]
        trd = ((x.sg * x.quantity) * (fc[x.pi.to_numpy(), np.clip(x.interval_id.to_numpy().astype(int) - 1, 0, NI - 1)] - x.price)).sum()
        U = P / SLIM[:, None]
        trd_ex = ((x.sg * x.quantity) * (fc[x.pi.to_numpy(), np.clip(x.interval_id.to_numpy().astype(int) - 1, 0, NI - 1)] - x.price))[x.ex.to_numpy()].sum()
        row = {"team": tm, "trade": trd, "trade_ex": trd_ex, "hold": hold, "settle": sett, "fees": x.fee.sum(),
               "gross_M": (np.abs(P) * fc).sum() / NI / 1e6, "util": np.abs(U).mean(), "at_lim": (np.abs(U) >= 0.999).mean(),
               "final_util": np.abs(U[:, -1]).mean(), "final_gross_M": (np.abs(P[:, -1]) * fc[:, -1]).sum() / 1e6}
        Pn = P / SLIM[:, None]
        for h in (1, 5, 20, 50):
            mv = lf[:, h:] - lf[:, :-h]
            row[f"corr_m{h}"] = np.corrcoef(Pn[:, :-h].ravel(), mv.ravel())[0, 1]
            row[f"hold_m{h}"] = (P[:, :-h] * fc[:, :-h] * mv).sum() / max((np.abs(P[:, :-h]) * fc[:, :-h]).sum(), 1) * 1e4
            row[f"ac{h}"] = np.corrcoef(Pn[:, :-h].ravel(), Pn[:, h:].ravel())[0, 1]
        row["corr_sig"] = np.corrcoef(Pn.ravel(), al.ravel())[0, 1]
        for fm, msk in (("leg", ~np.isin(np.arange(300), [IX[p] for p in B[4]])), ("formula", np.isin(np.arange(300), [IX[p] for p in B[4]]))):
            row["hold_" + fm] = (P[msk, :-1] * np.diff(fc[msk], axis=1)).sum()
        # phase of the session for holding gains
        for a_, b_ in ((0, 20), (20, 100), (100, 200), (200, 300), (300, 380), (380, 399)):
            row[f"hold_{a_ + 1}-{b_ + 1}"] = (P[:, a_:b_] * np.diff(fc[:, a_:b_ + 1], axis=1)).sum()
        POS.append(row)
        for _, ev in evs.iterrows():
            p = IX.get(ev.product_id)
            if p is None:
                continue
            w0, w1 = int(ev.first_interval), int(ev.last_interval)
            jm = np.abs(np.diff(lf[p, w0 - 2:w1]))
            kl = w0 - 1 + int(jm.argmax())                       # landing interval (1-based) = biggest close-to-close move
            before = P[p, kl - 2]
            EV.append({"team": tm, "pos_before": before / SLIM[p], "gain": before * (fc[p, kl - 1] - fc[p, kl - 2]),
                       "jump_bps": (lf[p, kl - 1] - lf[p, kl - 2]) * 1e4, "pos_after": P[p, min(kl + 2, NI - 1)] / SLIM[p],
                       "abs_pre": np.abs(P[p, w0 - 2:kl - 1]).mean() / SLIM[p] if kl - 1 > w0 - 2 else 0.0,
                       "abs_out": np.abs(P[p, max(0, w0 - 12):w0 - 2]).mean() / SLIM[p] if w0 > 3 else 0.0})
    R["pos"] = pd.DataFrame(POS).set_index("team")
    R["events"] = pd.DataFrame(EV)
    # ---- FIFO holding times
    R["fifo"] = fifo(t[["team", "pi", "ts", "price", "sg", "quantity", "ex", "S"]])
    # ---- RFQs: what was asked, how many quoted, who won, customer accuracy at horizons
    rf["pi"] = rf.product_id.map(IX)
    rk = rf.interval_id.to_numpy() - 1
    sd = np.where(rf.customer_side == "BUY", 1.0, -1.0)
    o0 = lf[rf.pi.to_numpy(), np.maximum(rk - 1, 0)]
    acc = {}
    for h in (1, 2, 3, 4, 5, 6, 8, 10, 15):
        mv = (lf[rf.pi.to_numpy(), np.minimum(rk - 1 + h, NI - 1)] - o0) * sd
        acc[f"agree{h}"] = (mv > 0).astype(float)
        acc[f"nz{h}"] = (mv != 0).astype(float)
        acc[f"mv{h}"] = mv * 1e4
    A_ = pd.DataFrame(acc).assign(customer_id=rf.customer_id.to_numpy())
    R["cust_acc"] = A_.groupby("customer_id").sum().assign(n=A_.groupby("customer_id").size())
    rf["nb"] = pd.cut(rf.quantity * fc[rf.pi.to_numpy(), rk], [0, 400, 1600, 6000, 1e12], labels=["<400", "400-1.6k", "1.6k-6k", ">6k"])
    rf["filled"] = (rf.status == "filled").astype(float)
    R["rfq_nb"] = rf.groupby("nb", observed=True).agg(n=("filled", "size"), filled=("filled", "sum"), dq=("dealers_quoting", "sum"))
    R["rfq_win"] = rf[rf.filled > 0].groupby(["winner_team", "nb"], observed=True).size()
    R["rfq_status"] = rf.status.value_counts()
    # ---- results
    fp = rd(z, s, "final_pnl.csv")
    R["final"] = fp[[c for c in fp.columns if not c.startswith("position_")]].assign(team=lambda d: d.team.astype(str)).set_index("team")
    R["breaches"] = rd(z, s, "breaches.csv").assign(team=lambda d: d.team.astype(str)).set_index("team")
    R["check_settle_vs_fc"] = float(np.nanmedian(np.abs(np.log(Sv / fc[:, -1]))) * 1e4)
    with open(Path(od) / f"s{s}.pkl", "wb") as f:
        pickle.dump(R, f)
    print(f"session {s} done in {time.time() - t0:.0f} s ({len(t)} fills)", flush=True)


def main():
    if sys.argv[1] == "extract":
        zp, od = sys.argv[2], sys.argv[3]
        Path(od).mkdir(parents=True, exist_ok=True)
        B = rules()
        for s in sys.argv[4:]:
            if (Path(od) / f"s{s}.pkl").exists():
                continue
            extract(zp, od, int(s), B)
            gc.collect()
    elif sys.argv[1] == "report":
        from live8_full_report import report
        report(sys.argv[2])


if __name__ == "__main__":
    main()
