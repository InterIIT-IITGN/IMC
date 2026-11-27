"""Live-like points of R8 candidates: our row on the R7 LIVE table, the other 22 teams scaled to R8 levels.

Why: in the real-time backtester most bots in a field are our own variants, so its points ranking mostly says which of
our siblings wins PnL rank among clones (E17 / E18 caveat). Live we are one bot among 22 other teams. The R7 live table
(r7/scoring.csv, organisers) is the best picture of such a field: PnL ranks tight at the top (95.6k, 73.2k, 72.7k,
71.1k ...), flow ranks wide (orders 7.2k, 6.9k, 4.8k ... a session).

Model (the team's "R7 proxy" of round8 E2 / E4, extended):
  ours   = our R7 row (bhavay_r7_v2 live) x (raj_v3 / bhavay_r8 in real time, E12: PnL 2.47, notional 1.87, orders 2.55)
           x (variant / raj_v3, paired, same sessions)
  others = their R7 rows x g_pnl (PnL) and x g_flow (notional and orders): how much stronger the R8 field is than R7
           ported, unknown, so a grid g in {1, 1.5, 2, 2.5, 3} for each (25 fields); PS rule (quadratic, dense, N 23).
Reported: points on the diagonal g_pnl = g_flow and the grid mean (the number to rank on).

    python -m round8.harsh.live_points                              # the published real-time results (E14, E17, E18)
    python -m round8.harsh.live_points --dir round8/results/bt_e19_h --base raj_v3     # a real-time results folder
    python -m round8.harsh.live_points --grid                       # the points surface around raj_v3 (PnL x flow)
"""
import argparse
import csv
import glob
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
G = (1.0, 1.5, 2.0, 2.5, 3.0)
BASE = (2.47, 1.87, 2.55)          # raj_v3 / bhavay_r8 (R7 submission port), E12 real time: PnL, notional, orders

# per-session means from the real-time backtester (Kalp's session / round8/experiments_log.md on kalp_r8):
# name: (run, base name, (pnl, notional M, orders), (base pnl, base notional M, base orders), note)
PUBLISHED = [
    ("raj_v3", "E14", "raj_v3", (261.4, 31.80, 8542), (261.4, 31.80, 8542), "base"),
    ("q_alpha 3 (harsh base)", "E14", "harsh_v1", (256.8, 29.19, 7734), (245.6, 28.56, 7292), "best_r8_qa3 vs harsh_v1"),
    ("q_alpha 2 (harsh base)", "E14", "harsh_v1", (256.8, 26.74, 7009), (245.6, 28.56, 7292), "best_r8 vs harsh_v1"),
    ("harsh_v1 (gap trades)", "E14", "raj_v3", (245.6, 28.56, 7292), (261.4, 31.80, 8542), "vs raj_v3"),
    ("q_alpha 3 (harsh base)", "E17", "harsh_v1", (182.7, 16.56, 4463), (179.6, 17.56, 4428), "best_r8_qa3 vs harsh_v1"),
    ("R_L2c (cut 10)", "E17", "raj_v3", (223.7, 16.53, 4106), (202.3, 20.74, 5785), ""),
    ("R_L1off (no smart)", "E17", "raj_v3", (201.5, 19.11, 4946), (202.3, 20.74, 5785), ""),
    ("R_LC (cut + no smart)", "E17", "raj_v3", (238.2, 12.37, 3064), (202.3, 20.74, 5785), ""),
    ("R_qa2_L2c", "E18/30", "raj_v3", (262.9, 13.26, 2932), (205.0, 20.37, 6152), "E18 leader in its own arena"),
    ("R_L2c20 (cut 20)", "E18/30", "raj_v3", (224.2, 19.31, 4524), (205.0, 20.37, 6152), ""),
    ("R_L2cBig (cut 10, size 10)", "E18/30", "raj_v3", (206.1, 18.81, 6138), (205.0, 20.37, 6152), ""),
    ("R_L2c30 (cut 30)", "E18/30", "raj_v3", (199.2, 21.51, 5446), (205.0, 20.37, 6152), ""),
    ("R_L2c (cut 10)", "E18/30", "raj_v3", (257.3, 12.84, 2800), (205.0, 20.37, 6152), ""),
    ("R_L2c_flow13", "E18/30", "raj_v3", (259.0, 12.92, 2832), (205.0, 20.37, 6152), ""),
]


def r7_table():
    for p in (ROOT / "r7" / "scoring.csv", Path.home() / "Downloads" / "scoring.csv"):
        if p.exists():
            rows = list(csv.DictReader(open(p)))
            return {r["team"]: (float(r["mean_pnl"]), float(r["customer_notional"]), float(r["customer_orders"]))
                    for r in rows}
    raise SystemExit("r7/scoring.csv not found")


def ps_points(mp, mn, mo, P=2500.0, N=23):
    elig = [t for t in mp if mp[t] > 0]

    def dense(v):
        u = sorted(set(v.values()), reverse=True)
        return {t: u.index(x) for t, x in v.items()}

    rp = dense({t: mp[t] for t in elig})
    fl = [t for t in elig if mo[t] > 0]
    rv = dense({t: mn[t] for t in fl})
    ro = dense({t: mo[t] for t in fl})
    f = lambda r: ((N - r) / N) ** 2
    out = {}
    for t in mp:
        out[t] = ((P * f(rp[t]) if t in rp else 0.0) + (P / 2 * f(rv[t]) if t in rv else 0.0)
                  + (P / 2 * f(ro[t]) if t in ro else 0.0), rp.get(t), rv.get(t), ro.get(t))
    return out


def live_points(r_pnl, r_not, r_ord, T=None, us="3089"):
    """(diagonal points per g, grid mean, ranks at g = 2) for a variant with these ratios to raj_v3."""
    T = T or r7_table()
    p0, n0, o0 = T[us]
    mine = (p0 * BASE[0] * r_pnl, n0 * BASE[1] * r_not, o0 * BASE[2] * r_ord)
    diag, grid, ranks = [], [], None
    for gp in G:
        for gf in G:
            mp = {t: v[0] * gp for t, v in T.items()}
            mn = {t: v[1] * gf for t, v in T.items()}
            mo = {t: v[2] * gf for t, v in T.items()}
            mp[us], mn[us], mo[us] = mine
            pts = ps_points(mp, mn, mo)[us]
            grid.append(pts[0])
            if gp == gf:
                diag.append(pts[0])
                if gp == 2.0:
                    ranks = pts[1:]
    return diag, sum(grid) / len(grid), ranks


def show(rows, T):
    print(f"{'variant':30s} {'run':7s} {'xPnL':>6s} {'xNot':>6s} {'xOrd':>6s} "
          + "".join(f"{'g=' + format(g, '.1f'):>7s}" for g in G) + f" {'grid':>6s} {'d vs base':>9s}  ranks@g2")
    for name, run, rp, rn, ro in rows:
        diag, mean, ranks = live_points(rp, rn, ro, T)
        b = live_points(1.0, 1.0, 1.0, T)[1]
        print(f"{name:30s} {run:7s} {rp:6.3f} {rn:6.3f} {ro:6.3f} " + "".join(f"{x:7.0f}" for x in diag)
              + f" {mean:6.0f} {mean - b:+9.0f}  {ranks}")


def from_dir(d, base):
    S = []
    for f in sorted(glob.glob(str(Path(d) / "s*" / "summary.json"))):
        try:
            j = json.load(open(f))
        except Exception:
            continue
        if j.get("status") == "completed" and j.get("dealers"):
            S.append(j["dealers"])
    if not S:
        raise SystemExit(f"no completed sessions in {d}")
    names = [v for v in S[0] if not v.startswith(("crowd", "impact"))]
    print(f"# {d}: {len(S)} completed sessions, paired vs {base}\n")
    print(f"{'variant':16s} {'n':>4s} {'pnl':>9s} {'dpnl':>8s} {'se':>6s} {'t':>5s} {'ahead':>5s} {'orders':>7s} {'dord':>6s} "
          f"{'t':>5s} {'notM':>6s} {'dnot':>6s} {'t':>5s}")

    def st(x):
        n = len(x); m = sum(x) / n
        se = math.sqrt(sum((v - m) ** 2 for v in x) / (n - 1) / n) if n > 1 else float("nan")
        return m, se, (m / se if se == se and se > 1e-9 * max(1.0, abs(m)) else 0.0)

    rows = []
    for v in names:
        R = [s for s in S if v in s and base in s]
        g = lambda s, k: float(s.get(k, 0.0))
        P = [g(s[v], "pnl") for s in R]; Pb = [g(s[base], "pnl") for s in R]
        O = [g(s[v], "customer_trades") for s in R]; Ob = [g(s[base], "customer_trades") for s in R]
        N = [g(s[v], "customer_notional") / 1e6 for s in R]; Nb = [g(s[base], "customer_notional") / 1e6 for s in R]
        dp = st([a - b for a, b in zip(P, Pb)]); do = st([a - b for a, b in zip(O, Ob)])
        dn = st([a - b for a, b in zip(N, Nb)])
        ahead = sum(a > b for a, b in zip(P, Pb)) / len(R)
        mP, mPb = sum(P) / len(R), sum(Pb) / len(R)
        mO, mOb = sum(O) / len(R), sum(Ob) / len(R)
        mN, mNb = sum(N) / len(R), sum(Nb) / len(R)
        print(f"{v:16s} {len(R):4d} {mP:9,.0f} {dp[0]:+8,.0f} {dp[1]:6,.0f} {dp[2]:+5.1f} {ahead:5.2f} {mO:7,.0f} "
              f"{do[0]:+6,.0f} {do[2]:+5.1f} {mN:6.2f} {dn[0]:+6.2f} {dn[2]:+5.1f}")
        rows.append((v, "", mP / mPb, mN / mNb, mO / mOb))
    print("\nLive-like points (our row on the R7 live table, others x g):\n")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=None, help="real-time results folder (s*/summary.json)")
    ap.add_argument("--base", default="raj_v3")
    ap.add_argument("--grid", action="store_true")
    a = ap.parse_args()
    T = r7_table()
    if a.grid:
        fl = (0.7, 0.85, 1.0, 1.15, 1.3, 1.5, 2.0)
        print("grid-mean points of raj_v3 x (PnL multiplier, flow multiplier on orders and notional)")
        print("pnl \\ flow " + "".join(f"{f:7.2f}" for f in fl))
        for p in (0.8, 0.9, 0.95, 1.0, 1.05, 1.1, 1.2, 1.3):
            print(f"{p:9.2f}  " + "".join(f"{live_points(p, f, f, T)[1]:7.0f}" for f in fl))
        return
    if a.dir:
        show(from_dir(a.dir, a.base), T)
        return
    rows = [(n, run, p[0] / b[0], p[1] / b[1], p[2] / b[2]) for n, run, _, p, b, _ in PUBLISHED]
    print("Published real-time results, each as a ratio to its own base (same sessions), scored as if applied to raj_v3:\n")
    show(rows, T)


if __name__ == "__main__":
    main()
