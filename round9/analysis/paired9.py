"""Paired differences of variants against their reference, same sessions (real-time backtester results).

    python3 round9/analysis/paired9.py round9/results/bt9_imp [variant=reference ...]

Default pairs: the bt9_imp field (round9/fields/bt9_imp.json). Per pair: mean difference in PnL, customer orders and
customer notional per session, its standard error and t, and how often the variant was ahead. Only sessions where both bots
finished (summary.json present) count.
"""
import glob
import json
import math
import os
import sys

PAIRS = ["pnl_nf=pnl1", "pnl_ros=pnl_nf", "pnl_frz=pnl_nf", "pnl_fade=pnl_nf", "pnl_lim=pnl_nf",
         "own_ord=own_base", "own_open=own_base", "own_tox=own_base", "own_base=pnl1", "pnl1=raj_v3"]


def stats(d):
    n = len(d)
    m = sum(d) / n
    se = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1) / n) if n > 1 else float("nan")
    return m, se, (m / se if se and se == se and se > 0 else float("nan"))


def main():
    out = sys.argv[1]
    pairs = [p.split("=") for p in (sys.argv[2:] or PAIRS)]
    R = []
    for d in sorted(glob.glob(os.path.join(out, "s*"))):
        if os.path.exists(os.path.join(d, "summary.json")) and os.path.exists(os.path.join(d, "results.json")):
            R.append((os.path.basename(d), json.load(open(os.path.join(d, "results.json")))["results"]))
    print(f"{out}: {len(R)} sessions\n")
    print("per bot (mean per session):")
    names = sorted({n for _, r in R for n in r}, key=lambda n: -sum(r[n]["pnl"] for _, r in R if n in r) / len(R))
    for n in names:
        rows = [r[n] for _, r in R if n in r]
        print(f"  {n:10s} pnl {sum(x['pnl'] for x in rows) / len(rows):>9,.0f}  orders {sum(x['customer_trades'] for x in rows) / len(rows):>7,.0f}"
              f"  notional {sum(x['customer_notional'] for x in rows) / len(rows) / 1e6:6.2f}M  fees {sum(x['fees_paid'] for x in rows) / len(rows):>7,.0f}"
              f"  pen {sum(x['penalties_paid'] for x in rows) / len(rows):>6,.0f}  breaches {sum(x['breach_count'] for x in rows)}")
    print("\npaired: variant - reference")
    print(f"  {'variant':10s} {'reference':10s} {'n':>3s} {'dPnL':>9s} {'se':>7s} {'t':>6s} {'ahead':>6s} {'dorders':>8s} {'t':>6s} {'dnotM':>7s} {'t':>6s}")
    for a, b in pairs:
        S = [r for _, r in R if a in r and b in r]
        if len(S) < 2:
            print(f"  {a:10s} {b:10s} fewer than 2 sessions")
            continue
        dp = [r[a]["pnl"] - r[b]["pnl"] for r in S]
        do = [r[a]["customer_trades"] - r[b]["customer_trades"] for r in S]
        dn = [(r[a]["customer_notional"] - r[b]["customer_notional"]) / 1e6 for r in S]
        m, se, t = stats(dp)
        mo, _, to = stats(do)
        mn, _, tn = stats(dn)
        ahead = sum(x > 0 for x in dp) / len(dp)
        print(f"  {a:10s} {b:10s} {len(S):3d} {m:+9,.0f} {se:7,.0f} {t:+6.1f} {ahead:6.2f} {mo:+8,.0f} {to:+6.1f} {mn:+7.2f} {tn:+6.1f}")


if __name__ == "__main__":
    main()
