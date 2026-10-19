"""Score arena sessions exactly as the problem statement scores a round, with a bootstrap.

Rules implemented (IMC_TRADING.pdf, "Scoring mechanism"):
  * A. Net PnL: teams with a positive average PnL, ranked by average PnL over the round's sessions -> ((N-r)/N)^2 * P
  * B. Customer volume: teams with positive average PnL and >= 1 customer trade, by summed notional -> ((N-r)/N)^2 * P/2
  * C. Customer orders: same teams as B, by summed filled RFQs -> ((N-r)/N)^2 * P/2
  * N = number of submissions; r = 0 for first; ineligible teams are removed and the eligible ones re-ranked
  * PnL and notional rounded to 0.01 before ranking; tied teams share equally the points of the ranks they occupy
  * zero or negative average PnL -> no points in any ranking

    python eval/round_score.py eval/out/real_rfq3.json [more.json ...] [--P 100] [--exclude a,b] [--boot 2000]
Bootstrap resamples sessions (as a fresh "round" of the same size) to give P(1st) and points percentiles.
"""
import argparse
import json
import random
import statistics as st
from collections import defaultdict
from pathlib import Path


def rank_points(values, eligible, n, weight):
    """values {team: metric}; higher is better. Ties share the points of the ranks they occupy."""
    order = sorted((t for t in values if t in eligible), key=lambda t: -values[t])
    pts, i = {t: 0.0 for t in values}, 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        share = sum(weight * ((n - r) / n) ** 2 for r in range(i, j + 1)) / (j - i + 1)
        for t in order[i:j + 1]:
            pts[t] = share
        i = j + 1
    return pts


def round_points(sessions, teams, P=100.0):
    avg = {t: round(st.mean(s[t]["pnl"] for s in sessions), 2) for t in teams}
    notional = {t: round(sum(s[t]["notional"] for s in sessions), 2) for t in teams}
    orders = {t: sum(s[t]["cust"] for s in sessions) for t in teams}
    n = len(teams)
    elig_a = {t for t in teams if avg[t] > 0}
    elig_bc = {t for t in elig_a if orders[t] >= 1}
    a = rank_points(avg, elig_a, n, P)
    b = rank_points(notional, elig_bc, n, P / 2)
    c = rank_points(orders, elig_bc, n, P / 2)
    return {t: {"total": a[t] + b[t] + c[t], "A": a[t], "B": b[t], "C": c[t], "avg_pnl": avg[t],
                "notional": notional[t] / len(sessions), "orders": orders[t] / len(sessions)} for t in teams}


def load(paths):
    out = []
    for p in paths:
        out += json.loads(Path(p).read_text())["sessions"]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--P", type=float, default=100.0)
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--exclude", default="")
    a = ap.parse_args()
    sessions = load(a.files)
    excl = set(filter(None, a.exclude.split(",")))
    teams = [k for k in sessions[0] if not k.startswith("_") and k not in excl]
    sessions = [s for s in sessions if all(t in s for t in teams)]
    full = round_points(sessions, teams, a.P)

    rng = random.Random(0)
    first, neg, tot = defaultdict(int), defaultdict(int), defaultdict(list)
    for _ in range(a.boot):
        samp = [rng.choice(sessions) for _ in sessions]
        r = round_points(samp, teams, a.P)
        first[max(teams, key=lambda t: r[t]["total"])] += 1
        for t in teams:
            tot[t].append(r[t]["total"])
            neg[t] += r[t]["avg_pnl"] <= 0

    pnl = {t: [s[t]["pnl"] for s in sessions] for t in teams}
    print(f"{len(sessions)} sessions, N = {len(teams)} teams, P = {a.P:.0f}\n")
    print("| # | Bot | Points | A (PnL) | B (notional) | C (orders) | avg PnL ± SE | % sessions > 0 | orders/session | "
          "notional/session | median pts (5–95%) | P(1st) | P(avg PnL ≤ 0) |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for i, t in enumerate(sorted(teams, key=lambda t: -full[t]["total"]), 1):
        f, q = full[t], sorted(tot[t])
        se = st.pstdev(pnl[t]) / len(pnl[t]) ** 0.5
        pos = sum(x > 0 for x in pnl[t]) / len(pnl[t])
        print(f"| {i} | {t} | **{f['total']:.1f}** | {f['A']:.1f} | {f['B']:.1f} | {f['C']:.1f} | "
              f"{f['avg_pnl']:+.2f} ± {se:.2f} | {100 * pos:.0f} | {f['orders']:.1f} | {f['notional']:,.0f} | "
              f"{q[len(q) // 2]:.0f} ({q[int(.05 * len(q))]:.0f}–{q[int(.95 * len(q))]:.0f}) | "
              f"{100 * first[t] / a.boot:.0f}% | {100 * neg[t] / a.boot:.0f}% |")


if __name__ == "__main__":
    main()
