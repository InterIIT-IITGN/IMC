"""Competition points for a simulated round (PS-PDF quadratic rule, CLAUDE.md): N teams, rank r = 0 for 1st (dense),
((N - r) / N)^2 x weight; PnL weight P, volume and orders P/2 each; only teams with a positive average PnL are ranked,
volume/orders only among those with >= 1 customer trade.

Rivals (the 22 R4 teams other than 3089, field_r4.json):
    PnL_j(session)   = arb_mult x arb_ratio_j x refarb(session) - cost_scale x (subsidy the field paid on RFQs j won)
    orders_j, notional_j = the RFQs the field model gave to team j in the simulated sessions.
arb_mult = 1.51 makes the best rival earn what the best R4 team earned on the R4 live paths (223k vs 148k for refarb).
"""
import numpy as np

ARB_MULT = 1.506


def ranks(values):
    """Dense rank, 0 = best (largest)."""
    u = sorted(set(values), reverse=True)
    pos = {v: i for i, v in enumerate(u)}
    return [pos[v] for v in values]


def score(teams, P=1000.0):
    """teams: {name: (mean_pnl, orders, notional)} -> {name: (total, pnl_pts, vol_pts, ord_pts)}."""
    N = len(teams)
    elig = [t for t, v in teams.items() if v[0] > 0]
    out = {t: (0.0, 0.0, 0.0, 0.0) for t in teams}
    if not elig:
        return out
    rp = dict(zip(elig, ranks([teams[t][0] for t in elig])))
    cust = [t for t in elig if teams[t][1] > 0]
    rv = dict(zip(cust, ranks([teams[t][2] for t in cust]))) if cust else {}
    ro = dict(zip(cust, ranks([teams[t][1] for t in cust]))) if cust else {}
    f = lambda r: ((N - r) / N) ** 2
    for t in elig:
        a = f(rp[t]) * P
        b = f(rv[t]) * P / 2 if t in rv else 0.0
        c = f(ro[t]) * P / 2 if t in ro else 0.0
        out[t] = (a + b + c, a, b, c)
    return out


def round_points(sessions, label, field, arb_mult=ARB_MULT, cost_scale=1.0, P=1000.0, rival_pnl_add=0.0):
    """sessions: list of run_session results (each with res['refarb']). Returns dict with our points, ranks, inputs."""
    S = len(sessions)
    ours = [s["dealers"][label] for s in sessions]
    me = (float(np.mean([d["pnl"] for d in ours])), float(sum(d["cust_trades"] for d in ours)),
          float(sum(d["cust_notional"] for d in ours)))
    teams = {"US": me}
    for t in field.teams:
        pnl = np.mean([arb_mult * field.arb_ratio[t] * s["refarb"] - cost_scale * s["rivals"].get(t, [0, 0, 0])[2]
                       for s in sessions]) + rival_pnl_add
        orders = sum(s["rivals"].get(t, [0, 0, 0])[0] for s in sessions)
        notl = sum(s["rivals"].get(t, [0, 0, 0])[1] for s in sessions)
        teams[t] = (float(pnl), float(orders), float(notl))
    sc = score(teams, P)
    names = list(teams)
    rp = dict(zip(names, ranks([teams[t][0] for t in names])))
    ro = dict(zip(names, ranks([teams[t][1] for t in names])))
    rv = dict(zip(names, ranks([teams[t][2] for t in names])))
    tot, a, b, c = sc["US"]
    return {"points": tot, "pnl_pts": a, "vol_pts": b, "ord_pts": c, "pnl": me[0], "orders": me[1], "notional": me[2],
            "rank_pnl": rp["US"] + 1, "rank_vol": rv["US"] + 1, "rank_ord": ro["US"] + 1, "eligible": me[0] > 0,
            "best_rival_pnl": max(v[0] for k, v in teams.items() if k != "US"),
            "top_orders": max(v[1] for k, v in teams.items() if k != "US"),
            "top_notional": max(v[2] for k, v in teams.items() if k != "US")}
