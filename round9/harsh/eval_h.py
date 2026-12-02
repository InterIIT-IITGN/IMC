"""Paired results and live-like points for a real-time backtester run (R9).

    python round9/harsh/eval_h.py out/bt9_harsh [--base raj_v3] [--boot 2000]

1. PAIRED, per session: each candidate minus the base (same seeds): PnL, filled orders, customer notional; mean, se, t, share
   of sessions ahead. Also each candidate's share of all customer fills / notional in the field.
2. LIVE-LIKE POINTS on the R8 LIVE table (r8/scoring.csv, organisers; the latest real 23-team field). Our R8 row is raj_v3 live
   (135.8k, 16.4M notional, 2,895 orders a session). A candidate's live row:
      PnL      = 135.8k x (candidate / raj_v3 in this run)
      flow     = the live R8 field total x (our live share + candidate share - raj_v3 share in this run): flow points are a share
                 of a fixed pool of RFQs (live R8 ~62k fills, 238M notional a session, ~all RFQs filled); the other teams lose
                 what we take, in proportion
   The other 22 teams: their R8 rows x g_pnl, flow shares unchanged (g_pnl in {1.0, 1.15, 1.3}: the field may get better).
   PS rule (quadratic, dense rank, r = 0 for 1st, N = 23, P = 2,500). The live row is always anchored on --anchor (raj_v3:
   the bot that produced our R8 live row); --base only picks the bot the paired table and P(> base) compare with.
   Bootstrap over sessions (and over g): P(candidate's live-like points > base's), p10-p90 of the difference.
3. HEALTH: sessions where a non-impact bot did not connect, stopped or halted are listed (move them aside and re-run).
"""
import argparse
import csv
import glob
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P_ROUND, N_TEAMS = 2500.0, 23
G = (1.0, 1.15, 1.3)


def sessions(d):
    S = []
    for f in sorted(glob.glob(str(Path(d) / "s*" / "summary.json"))):
        try:
            j = json.load(open(f))
        except Exception:
            continue
        if j.get("status") == "completed" and j.get("dealers"):
            S.append(j["dealers"])
    return S


def st(x):
    n = len(x)
    m = sum(x) / n
    se = math.sqrt(sum((v - m) ** 2 for v in x) / (n - 1) / n) if n > 1 else float("nan")
    return m, se, (m / se if se == se and se > 0 else 0.0)


def ps_points(mp, mn, mo):
    elig = [t for t in mp if mp[t] > 0]

    def dense(v):
        u = sorted(set(v.values()), reverse=True)
        return {t: u.index(x) for t, x in v.items()}
    rp = dense({t: mp[t] for t in elig})
    fl = [t for t in elig if mo[t] > 0]
    rv = dense({t: mn[t] for t in fl})
    ro = dense({t: mo[t] for t in fl})
    f = lambda r: ((N_TEAMS - r) / N_TEAMS) ** 2
    return {t: ((P_ROUND * f(rp[t]) if t in rp else 0.0) + (P_ROUND / 2 * f(rv[t]) if t in rv else 0.0)
                + (P_ROUND / 2 * f(ro[t]) if t in ro else 0.0), rp.get(t), rv.get(t), ro.get(t)) for t in mp}


def r8_live():
    rows = list(csv.DictReader(open(ROOT / "r8" / "scoring.csv")))
    return {r["team"]: (float(r["mean_pnl"]), float(r["customer_notional"]) / 100.0, float(r["customer_orders"]) / 100.0)
            for r in rows}


def live_row(T, x_pnl, d_sh_not, d_sh_ord, g, us="3089"):
    totN = sum(v[1] for v in T.values())
    totO = sum(v[2] for v in T.values())
    p0, n0, o0 = T[us]
    shN = min(0.95, max(0.0, n0 / totN + d_sh_not))
    shO = min(0.95, max(0.0, o0 / totO + d_sh_ord))
    kN = (1.0 - shN) / (1.0 - n0 / totN)
    kO = (1.0 - shO) / (1.0 - o0 / totO)
    mp = {t: v[0] * g for t, v in T.items()}
    mn = {t: v[1] * kN for t, v in T.items()}
    mo = {t: v[2] * kO for t, v in T.items()}
    mp[us], mn[us], mo[us] = p0 * x_pnl, shN * totN, shO * totO
    return ps_points(mp, mn, mo)[us]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--base", default="raj_v3")
    ap.add_argument("--anchor", default="raj_v3", help="the bot behind our R8 live row")
    ap.add_argument("--transfer", default="ratio", choices=("ratio", "add"),
                    help="live PnL = anchor's live PnL x (candidate / anchor) [ratio], or + (candidate - anchor) [add]. "
                         "ratio scales flow costs up with the book (~3x here); add keeps them at their local size")
    ap.add_argument("--k", type=float, default=1.0,
                    help="--transfer add: live PnL = anchor live + k x (candidate - anchor) local. Live R8 vs this laptop: raj_v3's "
                         "book 182k vs 85.5k, its flow cost 56k vs 26.8k (both ~2.1x), so k = 2.1 matches both parts")
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--us-live", dest="us_live", default="3089")
    a = ap.parse_args()
    S = sessions(a.dir)
    if not S:
        raise SystemExit(f"no completed sessions in {a.dir}")
    for i, s in enumerate(S):
        bad = [v for v, r in s.items() if not v.startswith("impact") and (not r.get("connected", True) or r.get("stopped"))]
        if bad:
            print(f"WARNING: session #{i} has bots that did not connect or stopped: {bad}")
    names = [v for v in S[0] if not v.startswith(("crowd", "impact"))]
    g = lambda s, v, k: float(s[v].get(k, 0.0))
    totO = [sum(g(s, v, "customer_trades") for v in s) for s in S]
    totN = [sum(g(s, v, "customer_notional") for v in s) for s in S]
    print(f"# {a.dir}: {len(S)} completed sessions, paired vs {a.base}\n")
    print(f"{'bot':12s} {'pnl':>8s} {'dpnl':>8s} {'se':>6s} {'t':>5s} {'ahead':>5s} {'orders':>7s} {'dord':>7s} {'t':>5s} "
          f"{'notM':>6s} {'dnotM':>6s} {'t':>5s} {'shO%':>5s} {'shN%':>5s} {'brch':>4s} {'pen':>6s}")
    stats = {}
    for v in names:
        P = [g(s, v, "pnl") - g(s, a.base, "pnl") for s in S]
        O = [g(s, v, "customer_trades") - g(s, a.base, "customer_trades") for s in S]
        Nn = [(g(s, v, "customer_notional") - g(s, a.base, "customer_notional")) / 1e6 for s in S]
        dp, do, dn = st(P), st(O), st(Nn)
        mp = sum(g(s, v, "pnl") for s in S) / len(S)
        mo = sum(g(s, v, "customer_trades") for s in S) / len(S)
        mn = sum(g(s, v, "customer_notional") for s in S) / len(S) / 1e6
        sho = sum(g(s, v, "customer_trades") / t for s, t in zip(S, totO)) / len(S)
        shn = sum(g(s, v, "customer_notional") / t for s, t in zip(S, totN)) / len(S)
        br = sum(g(s, v, "breach_count") for s in S)
        pen = sum(g(s, v, "penalties_paid") for s in S) / len(S)
        ahead = sum(x > 0 for x in P) / len(S)
        print(f"{v:12s} {mp:8,.0f} {dp[0]:+8,.0f} {dp[1]:6,.0f} {dp[2]:+5.1f} {ahead:5.2f} {mo:7,.0f} {do[0]:+7,.0f} {do[2]:+5.1f} "
              f"{mn:6.2f} {dn[0]:+6.2f} {dn[2]:+5.1f} {100 * sho:5.1f} {100 * shn:5.1f} {br:4.0f} {pen:6.0f}")
        stats[v] = True

    # live-like points, anchored on a.anchor, bootstrap over sessions and g
    T = r8_live()
    rng = random.Random(7)
    anc = a.anchor

    def ratios(idx):
        pa = sum(g(S[i], anc, "pnl") for i in idx)
        out = {}
        for v in names:
            pv = sum(g(S[i], v, "pnl") for i in idx)
            so = sum(g(S[i], v, "customer_trades") / totO[i] - g(S[i], anc, "customer_trades") / totO[i] for i in idx) / len(idx)
            sn = sum(g(S[i], v, "customer_notional") / totN[i] - g(S[i], anc, "customer_notional") / totN[i] for i in idx) / len(idx)
            if a.transfer == "add":
                out[v] = (1.0 + a.k * (pv - pa) / len(idx) / T[a.us_live][0], sn, so)
            else:
                out[v] = (pv / pa if pa > 0 else 0.0, sn, so)
        return out

    full = ratios(range(len(S)))
    print(f"\nLive-like points on the R8 live table (our R8 row = {anc} live; candidate = its PnL {a.transfer} / share change vs {anc}), "
          f"others' PnL x g; P and p10-p90 are vs {a.base}\n")
    print(f"{'bot':12s} {'xPnL':>6s} {'dshN%':>6s} {'dshO%':>6s} " + "".join(f"{'g=' + format(x, '.2f'):>9s}" for x in G)
          + f" {'mean':>6s} {'ranks@g1.15':>13s} {'P(>base)':>8s} {'p10-p90':>11s}")
    boots = {v: [] for v in names}
    for _ in range(a.boot):
        idx = [rng.randrange(len(S)) for _ in S]
        r = ratios(idx)
        gg = rng.choice(G)
        b0 = live_row(T, *r[a.base], gg)[0]
        for v in names:
            boots[v].append(live_row(T, *r[v], gg)[0] - b0)
    for v in names:
        xp, sn, so = full[v]
        pts = [live_row(T, xp, sn, so, x) for x in G]
        mean = sum(p[0] for p in pts) / len(pts)
        b = sorted(boots[v])
        pgt = sum(x > 0 for x in b) / len(b)
        print(f"{v:12s} {xp:6.3f} {100 * sn:+6.2f} {100 * so:+6.2f} " + "".join(f"{p[0]:9.0f}" for p in pts)
              + f" {mean:6.0f} {str(pts[1][1:]):>13s} {pgt:8.2f} {b[len(b) // 10]:+5.0f}/{b[9 * len(b) // 10]:+.0f}")


if __name__ == "__main__":
    main()
