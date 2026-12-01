"""What do the R8 leaders do that we do not? Rebuilds our RFQ signal on live sessions and measures every team against it.

    python round9/analysis/live8_deep.py DIR 1 60 ...     # files as in live8.py, plus sessions__session_<x>__rfq.csv

alpha(p, k)   our expected log move of product p from the open of interval k (this interval's RFQs included), linear decay over
              the 6-interval horizon, R8 roster / vol / rules of the submitted bot (round8/strategies/raj_r8_v3.py)
alpha2(p, k)  the same right after the match of interval k (what a customer fill still has to come)
Sections: 1 signal quality, 2 customer fills vs the signal, 3 positions (limit use, gain per unit held), 4 what late exchange
trades respond to, 5 limits and penalties, 6 customer clearing edge against alpha. Read-only diagnostic.
"""
import gc
import importlib.util
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from live8 import SP, load  # noqa: E402

H, NI = 6, 400
IDS = list(SP)
IX = {p: i for i, p in enumerate(IDS)}
LIM = np.array([float(SP[p]["interval_max_long"]) for p in IDS])
SLIM = np.array([float(SP[p]["max_long"]) for p in IDS])
MAXR = np.array([float(SP[p]["max_risk"]) for p in IDS])
K_ = np.array([float(SP[p]["liquidity"]) for p in IDS])
FOC = ["7882", "5709", "5624", "2152", "4389", "8511", "7669", "9786", "2792", "3089"]
TB = [-9, 0.25, 0.5, 1, 2, 3, 9]


def bot():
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
    return W, np.array([IX[p] for p in legs]), var, m.ROSTER


def signal(d, s, fc, B):
    """alpha, alpha2 (300 x 400, log) from rfq.csv and the fair at the interval opens (fc: close of the interval before)."""
    W, li, var, ro = B
    rf = pd.read_csv(f"{d}/sessions__session_{s}__rfq.csv", usecols=["interval_id", "customer_id", "product_id", "customer_side"])
    pi = rf.product_id.map(IX).to_numpy()
    sd = np.where(rf.customer_side == "BUY", 1.0, -1.0)
    x = rf.customer_id.map(ro).fillna(0.5).to_numpy()
    k = rf.interval_id.to_numpy()
    A = np.zeros((NI + 2, len(li)))
    al, al2 = np.zeros((300, NI)), np.zeros((300, NI))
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
        m2 = sum(A[kk - a] * (H - 1 - a) / H for a in range(H) if kk - a >= 1)
        al[:, kk - 1] = beta @ m
        al2[:, kk - 1] = beta @ m2
    return al, al2


def wls(x, y):
    x, y = np.asarray(x), np.asarray(y)
    return (x @ y) / max(x @ x, 1e-30), np.corrcoef(x, y)[0, 1]


def main():
    d, sess = sys.argv[1], sys.argv[2:]
    n = len(sess)
    B = bot()
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 400)
    S1, CU, PO, LT, EDG, ALLC = [], [], [], [], [], []
    for s in sess:
        t = load(d, s)
        e = t[t.ex]
        fc = e.groupby(["product_id", "interval_id"], observed=True).F.last().unstack()
        fc = fc.reindex(index=IDS, columns=range(1, NI + 1)).ffill(axis=1).bfill(axis=1).to_numpy()
        al, al2 = signal(d, s, fc, B)
        lf = np.log(fc)
        opn = np.concatenate([lf[:, :1], lf[:, :-1]], axis=1)           # fair at the open of each interval
        # 1 signal quality: realised move over the next h intervals on alpha
        for h in (1, 2, 4, 6, 8):
            mv = lf[:, h - 1:NI - 1] - opn[:, :NI - h]
            b, c = wls(al[:, :NI - h].ravel(), mv.ravel())
            S1.append((h, b, c))
        tp = t.product_id.astype(str).map(IX).to_numpy()
        kk = t.interval_id.to_numpy().astype(int) - 1
        ok = (kk >= 0) & (kk < NI)
        t["a"] = np.where(ok, al[tp, np.clip(kk, 0, NI - 1)], 0.0) * t.sg
        t["a2"] = np.where(ok, al2[tp, np.clip(kk, 0, NI - 1)], 0.0) * t.sg
        fut = lf[tp, np.clip(kk + H - 1, 0, NI - 1)]
        t["m5"] = (fut - np.log(t.F)) * t.sg
        # 2 customers against the signal (dealer's side: + = good for the dealer)
        c = t[~t.ex & ok & (kk < NI - H)].copy()
        c["e"] = (c.slip + c.prem) / c.nt
        c["pos0"] = (c.position_after - c.sg * c.quantity) * c.sg / LIM[c.product_id.astype(str).map(IX).to_numpy()]
        c["tight"] = pd.cut(c.quantity / LIM[c.product_id.astype(str).map(IX).to_numpy()], [0, 0.05, 0.1, 0.2, 0.4, 9],
                            labels=["<5%", "5-10%", "10-20%", "20-40%", ">40%"])
        c["nb"] = pd.cut(c.nt, [0, 400, 1600, 6000, 1e12], labels=["<400", "-1600", "-6000", "6000+"])
        ALLC.append(c[["team", "tight", "nb", "e", "a2", "m5", "nt"]])
        for k_ in ("e", "a2", "m5", "pos0"):
            c["w" + k_] = c[k_] * c.nt
        g = c.groupby("team", observed=True)
        CU.append(g[["nt", "we", "wa2", "wm5", "wpos0"]].sum().assign(n=g.size()))
        for tm in FOC:
            x = c[c.team == tm]
            x = x[(x.nt > 800) & (x.e.abs() < 0.015)]
            if len(x) > 50:
                q = np.polyfit(x.a2 * 1e4, x.e * 1e4, 1)
                EDG.append((tm, q[0], q[1], x.a2.std() * 1e4, len(x)))
        xx = c[(c.nt > 800) & (c.e.abs() < 0.015)]
        q = np.polyfit(xx.a2 * 1e4, xx.e * 1e4, 1)
        EDG.append(("ALL", q[0], q[1], xx.a2.std() * 1e4, len(xx)))
        # 3 positions at the close of each interval
        ls = t.groupby(["team", "product_id", "interval_id"], observed=True).position_after.last()
        for tm, z in ls.groupby(level=0, observed=True):
            P = z.droplevel(0).unstack().reindex(index=IDS, columns=range(1, NI + 1)).ffill(axis=1).fillna(0.0).to_numpy()
            V = P * fc
            dm = np.zeros_like(lf); dm[:, :-1] = np.diff(lf, axis=1)
            gain = (V[:, :-1] * dm[:, :-1]).sum()
            an = np.zeros_like(al2); an[:, :] = al2                   # expected move left after the match
            PO.append((tm, np.abs(V).sum() / NI / 1e6, gain, gain / max(np.abs(V).sum(), 1) * 1e4,
                       (V * an).sum() / max(np.abs(V).sum(), 1) * 1e4, np.mean(np.abs(P) / LIM[:, None]),
                       np.mean(np.abs(P) >= 0.9 * LIM[:, None]), np.mean(np.abs(P) > LIM[:, None] + 1e-9),
                       np.mean(np.abs(P) > SLIM[:, None] + 1e-9), np.mean(np.abs(P[:, -1]) / SLIM),
                       np.corrcoef((P / LIM[:, None]).ravel(), al2.ravel())[0, 1],
                       np.mean(np.abs(np.diff(P, axis=1)) / LIM[:, None])))
        # 4 what exchange trades respond to, by time
        e = t[t.ex & ok].copy()
        e["tb"] = pd.cut(e.dt, TB, labels=[f"<{x:g}" for x in TB[1:]])
        e["x"] = e.sg * e.X
        e["pos0"] = (e.position_after - e.sg * e.quantity) * e.sg / LIM[e.product_id.astype(str).map(IX).to_numpy()]
        e["capf"] = e.quantity / K_[e.product_id.astype(str).map(IX).to_numpy()]
        for k_ in ("a", "a2", "x", "m5", "pos0"):
            e["w" + k_] = e[k_] * e.nt
        e = e[e.team.isin(FOC)]
        g = e.groupby(["team", "tb"], observed=True)
        LT.append(g[["nt", "wa", "wa2", "wx", "wm5", "wpos0", "slip", "fee"]].sum().assign(n=g.size()))
        print("done", s, flush=True, file=sys.stderr)
        del t, e, c, xx, ls
        gc.collect()
    print(f"# {n} session(s)\n## 1 Our signal, live: slope and correlation of the realised fair move on alpha")
    print(pd.DataFrame(S1, columns=["h", "slope", "corr"]).groupby("h").mean().round(3).to_string())
    c = pd.concat(CU).groupby(level=0, observed=True).sum()
    o = pd.DataFrame({"fills": c.n / n, "nt_M": c.nt / n / 1e6, "edge": c.we / c.nt * 1e4, "our_alpha": c.wa2 / c.nt * 1e4,
                      "move_5int": c.wm5 / c.nt * 1e4, "pos_in_dir": c.wpos0 / c.nt})
    o["beyond_our_signal"] = o.move_5int - o.our_alpha
    o["total"] = o.edge + o.move_5int
    print("\n## 2 Customer fills (bps of notional, dealer's side): edge, what our signal predicted, what happened")
    print(o.sort_values("nt_M", ascending=False).round(2).to_string())
    p = pd.DataFrame(PO, columns=["team", "gross_M", "gain", "gain_bps_int", "alpha_held_bps", "util", "share>=90%lim", "share>int_lim",
                                  "share>sess_lim", "final_util", "corr_pos_alpha", "turn_per_int"]).groupby("team").mean()
    print("\n## 3 Positions at interval closes: gross held, gain per session, gain per unit held per interval, limit use")
    print(p.sort_values("gain", ascending=False).round(3).to_string())
    l = pd.concat(LT).groupby(level=[0, 1], observed=True).sum()
    print("\n## 4 Exchange trades by time: our alpha at the trade, impact already in their direction, move, position before (x limit)")
    z = pd.DataFrame({"n": l.n / n, "nt_M": l.nt / n / 1e6, "alpha_open": l.wa / l.nt * 1e4, "alpha_post": l.wa2 / l.nt * 1e4,
                      "impact": l.wx / l.nt * 1e4, "slip": l.slip / l.nt * 1e4, "move_5int": l.wm5 / l.nt * 1e4, "pos0": l.wpos0 / l.nt})
    z["net_bps"] = z.move_5int - z.impact + z.slip - l.fee / l.nt * 1e4
    z["net_k"] = z.net_bps * z.nt_M / 10
    for tm in FOC:
        if tm in z.index.get_level_values(0):
            print(f"\n{tm}"); print(z.loc[tm].round(2).to_string())
    C = pd.concat(ALLC)
    for c_ in ("e", "a2", "m5"):
        C[c_] *= 1e4
    print("## 7 All fills by size / interval limit and notional: fills per session, median edge, mean move, 7882 / 5709 / our share %")
    g = C.groupby(["nb", "tight"], observed=True)
    q = pd.DataFrame({"n": g.size() / n, "edge_p50": g.e.median(), "our_alpha": g.a2.mean(), "move5": g.m5.mean()})
    for tm in ("7882", "5709", "3089"):
        q["sh_" + tm] = C[C.team == tm].groupby(["nb", "tight"], observed=True).size() / g.size() * 100
    print(q.round(1).to_string())
    print("## 8 Fills by our alpha in the dealer's favour (bps): share of each team's notional, its edge, its total")
    C["ab"] = pd.cut(C.a2, [-999, -30, -10, 10, 30, 999])
    C["tot"] = (C.e + C.m5) * C.nt; C["en"] = C.e * C.nt
    for tm in FOC + ["ALL"]:
        y = C if tm == "ALL" else C[C.team == tm]
        g = y.groupby("ab", observed=True)
        print(tm, pd.DataFrame({"share": g.nt.sum() / y.nt.sum() * 100, "edge": g.en.sum() / g.nt.sum(), "total": g.tot.sum() / g.nt.sum()}).round(1).T.to_string(header=tm == FOC[0]))
    x = pd.DataFrame(EDG, columns=["team", "slope", "icpt", "sd_alpha", "n"]).groupby("team").mean()
    print("\n## 6 Winning edge (bps, orders > 800) = icpt + slope x alpha in the dealer's favour"); print(x.round(2).to_string())


if __name__ == "__main__":
    main()
