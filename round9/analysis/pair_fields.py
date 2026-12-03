"""Pair one seat across two real-time results folders that ran the same seeds (field I: our seat alone, raj_v3 in one
folder and the candidate in the other). Prints per-seed differences, the paired mean with its t, the rivals' PnL change
(how chaotic the field is between the two runs) and live-like points (round8/harsh/live_points.py) of the ratios.

    python3 round9/analysis/pair_fields.py out/bt9_ia raj_v3 out/bt9_ib c4s
"""
import glob
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from round8.harsh.live_points import live_points, r7_table  # noqa: E402

KEYS = ("pnl", "customer_trades", "customer_notional")


def load(d):
    out = {}
    for f in sorted(glob.glob(os.path.join(d, "s*", "summary.json"))):
        j = json.load(open(f))
        if j.get("status") == "completed" and j.get("dealers"):
            out[os.path.basename(os.path.dirname(f))] = j["dealers"]
    return out


def st(x):
    n = len(x); m = sum(x) / n
    se = math.sqrt(sum((v - m) ** 2 for v in x) / (n - 1) / n) if n > 1 else float("nan")
    return m, se, (m / se if se == se and se > 0 else float("nan"))


def main():
    da, va, db, vb = sys.argv[1:5]
    A, B = load(da), load(db)
    seeds = sorted(set(A) & set(B))
    print(f"# {vb} ({db}) vs {va} ({da}): {len(seeds)} paired sessions\n")
    print("| seed | " + " | ".join(f"{k} {va} | {k} {vb} | d" for k in KEYS) + " |")
    print("|---" * (1 + 3 * len(KEYS)) + "|")
    D = {k: [] for k in KEYS}
    for s in seeds:
        a, b = A[s][va], B[s][vb]
        cells = []
        for k in KEYS:
            x, y = float(a[k]), float(b[k]); D[k].append(y - x)
            cells += [f"{x:,.0f}", f"{y:,.0f}", f"{y - x:+,.0f}"]
        print(f"| {s} | " + " | ".join(cells) + " |")
    print()
    for k in KEYS:
        m, se, t = st(D[k])
        print(f"d{k}: {m:+,.0f} se {se:,.0f} t {t:+.1f}  ahead {sum(v > 0 for v in D[k])}/{len(D[k])}")
    rivals = sorted(set.intersection(*(set(A[s]) & set(B[s]) for s in seeds)) - {va, vb})
    rivals = [r for r in rivals if not r.startswith(("crowd", "impact"))]
    print("\nrivals' PnL change between the two runs (same seeds), mean |d| per session:")
    for r in rivals:
        d = [float(B[s][r]["pnl"]) - float(A[s][r]["pnl"]) for s in seeds]
        print(f"  {r:12s} mean {sum(d) / len(d):+9,.0f}  mean|d| {sum(map(abs, d)) / len(d):9,.0f}")
    mean = lambda X, v, k: sum(float(X[s][v][k]) for s in seeds) / len(seeds)
    rat = [mean(B, vb, k) / mean(A, va, k) for k in ("pnl", "customer_notional", "customer_trades")]
    T = r7_table()
    diag, grid, ranks = live_points(*rat, T)
    base = live_points(1.0, 1.0, 1.0, T)[1]
    print(f"\nlive-like points: ratios pnl {rat[0]:.3f} notional {rat[1]:.3f} orders {rat[2]:.3f}; diagonal "
          + " ".join(f"{x:.0f}" for x in diag) + f"; grid mean {grid:.0f} ({grid - base:+.0f} vs {va}); ranks at g 2 {ranks}")


if __name__ == "__main__":
    main()
