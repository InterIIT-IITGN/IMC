"""Paired report of an arena8 / bench_h bench file (every variant took the `ours` slot in the SAME sessions).

    python -m round8.harsh.report_h round8/harsh/results/A_tune.json [--base v3] [--r7proxy REF]

Per variant: mean PnL (se), paired difference to the base (se, t, sessions ahead), fills, notional, exchange impact,
penalties / breaches, worst session, the arena's PS points (field = the 22 others of the same sessions) and a paired
bootstrap of the points difference (sessions resampled together for both variants, 2,000 draws).

--r7proxy REF: also re-score our R7 live row scaled by variant / REF (PnL, notional, orders) on the R7 live table
(C:/Users/.../Downloads/scoring.csv or r7/scoring.csv), the way round8/experiments_log E2 did. REF should be the R7
submitted bot's port, since that is the bot that produced the R7 row.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def ps_points(mean_pnl, notional, fills, P=2500.0, N=23):
    elig = [t for t in mean_pnl if mean_pnl[t] > 0]

    def dense(vals):
        uniq = sorted(set(vals.values()), reverse=True)
        return {t: uniq.index(v) for t, v in vals.items()}

    rp = dense({t: mean_pnl[t] for t in elig})
    flow = [t for t in elig if fills[t] > 0]
    rv = dense({t: notional[t] for t in flow})
    ro = dense({t: fills[t] for t in flow})
    out = {}
    for t in mean_pnl:
        a = P * ((N - rp[t]) / N) ** 2 if t in rp else 0.0
        b = P / 2 * ((N - rv[t]) / N) ** 2 if t in rv else 0.0
        c = P / 2 * ((N - ro[t]) / N) ** 2 if t in ro else 0.0
        out[t] = (a + b + c, rp.get(t), rv.get(t), ro.get(t))
    return out


def arena_points(per_session, seeds):
    labs = list(per_session[str(seeds[0])].keys()) if str(seeds[0]) in per_session else list(per_session[seeds[0]].keys())
    g = lambda s: per_session.get(str(s), per_session.get(s))
    mp = {l: np.mean([g(s)[l]["pnl"] for s in seeds]) for l in labs}
    mn = {l: np.mean([g(s)[l]["notional"] for s in seeds]) for l in labs}
    mf = {l: np.mean([g(s)[l]["n_fill"] for s in seeds]) for l in labs}
    return ps_points(mp, mn, mf)["ours"]


def r7_table():
    for p in (Path.home() / "Downloads" / "scoring.csv", ROOT / "r7" / "scoring.csv"):
        if p.exists():
            rows = list(csv.DictReader(open(p)))
            return {r["team"]: (float(r["mean_pnl"]), float(r["customer_notional"]), float(r["customer_orders"])) for r in rows}
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--base", default=None)
    ap.add_argument("--r7proxy", default=None)
    ap.add_argument("--boot", type=int, default=2000)
    a = ap.parse_args()
    d = json.loads(Path(a.file).read_text())
    PS = d["per_session"]
    vs = list(PS)
    base = a.base or vs[0]
    seeds = sorted(set.intersection(*[set(map(int, PS[v])) for v in vs]))
    n = len(seeds)
    get = lambda v, s, k: PS[v][str(s)]["ours"][k]
    print(f"{a.file}: {n} sessions, opts {json.dumps(d.get('opts', {}))[:160]}")
    print(f"{'variant':12s} {'pnl':>8s} {'se':>6s} {'diff':>8s} {'se':>6s} {'t':>5s} {'ahead':>5s} {'worst':>8s} {'fills':>6s} "
          f"{'notnl':>6s} {'impact':>7s} {'pen':>5s} {'brch':>4s} {'pts':>5s} {'ranks':>10s} {'dpts':>6s} {'P(dpts>0)':>9s}")
    B = np.array([get(base, s, "pnl") for s in seeds])
    rng = np.random.default_rng(1)
    idx = rng.integers(0, n, size=(a.boot, n))
    base_pts = arena_points(PS[base], seeds)
    boot_base = None
    if a.boot:
        boot_base = np.array([arena_points(PS[base], [seeds[j] for j in row])[0] for row in idx])
    for v in vs:
        p = np.array([get(v, s, "pnl") for s in seeds])
        dd = p - B
        se_d = dd.std(ddof=1) / np.sqrt(n) if n > 1 else 0.0
        t = dd.mean() / se_d if se_d > 0 else 0.0
        f = np.mean([get(v, s, "n_fill") for s in seeds]); nt = np.mean([get(v, s, "notional") for s in seeds])
        imp = np.mean([get(v, s, "impact_cost") for s in seeds])
        pen = np.mean([get(v, s, "pen_int") + get(v, s, "pen_end") + get(v, s, "pen_mr") for s in seeds])
        br = np.mean([get(v, s, "breaches") for s in seeds])
        pts = arena_points(PS[v], seeds)
        pb = ""
        if a.boot and v != base:
            bv = np.array([arena_points(PS[v], [seeds[j] for j in row])[0] for row in idx])
            pb = f"{np.mean(bv - boot_base > 0):.2f}/{np.mean(bv - boot_base < 0):.2f}"
        print(f"{v:12s} {p.mean():8.0f} {p.std(ddof=1) / np.sqrt(n):6.0f} {dd.mean():+8.0f} {se_d:6.0f} {t:+5.1f} "
              f"{np.mean(dd > 0):5.2f} {p.min():8.0f} {f:6.0f} {nt / 1e6:5.1f}M {imp:7.0f} {pen:5.0f} {br:4.1f} {pts[0]:5.0f} "
              f"{str(pts[1:]):>10s} {pts[0] - base_pts[0]:+6.0f} {pb:>9s}")
    if a.r7proxy:
        T = r7_table()
        ref = a.r7proxy
        if T is None or ref not in PS:
            print("r7proxy: table or reference missing")
            return
        print(f"\nR7 live table proxy: our R7 row x (variant / {ref}) on PnL, notional, orders; others as in R7 live")
        mr = {k: np.mean([get(ref, s, k) for s in seeds]) for k in ("pnl", "notional", "n_fill")}
        for v in vs:
            mv = {k: np.mean([get(v, s, k) for s in seeds]) for k in ("pnl", "notional", "n_fill")}
            T2 = dict(T)
            p0, n0, o0 = T["3089"]
            T2["3089"] = (p0 * mv["pnl"] / mr["pnl"], n0 * mv["notional"] / mr["notional"], o0 * mv["n_fill"] / mr["n_fill"])
            pts = ps_points({t: x[0] for t, x in T2.items()}, {t: x[1] for t, x in T2.items()}, {t: x[2] for t, x in T2.items()})
            print(f"  {v:12s} x pnl {mv['pnl'] / mr['pnl']:5.2f} notional {mv['notional'] / mr['notional']:5.2f} "
                  f"orders {mv['n_fill'] / mr['n_fill']:5.2f} -> {pts['3089'][0]:6.0f} points, ranks {pts['3089'][1:]}")


if __name__ == "__main__":
    main()
