"""Competition points per the problem statement ("Scoring mechanism"), recomputed for rounds 1-3.

PS rule: points = ((N - r) / N)^2 x weight, r = 0 for the best team (1st gets full points), dense ranking, ties share the points
of the ranks they occupy, PnL and notional rounded to 0.01.
  A  net PnL         weight P    : teams with a positive average PnL
  B  customer volume weight P/2  : teams with positive average PnL and >= 1 customer trade, by notional
  C  customer orders weight P/2  : same teams, by RFQs filled
  zero or negative average PnL -> nothing from any ranking.  N = number of teams (23).  P = 100 / 100 / 1000 for R1 / R2 / R3.
The organisers' published tables (R1, R2 and R3) were computed with the linear rule of PARTICIPANTS.md instead: every team gets PnL
points, B and C ranked among all positive-PnL teams with N_p, even those with no customer trade. `--linear` reproduces them (max
diff 0.005 against r3/organiser_cumulative_linear.csv).

    python eval/points/official_points.py [--linear]     (writes eval/points/scoring_r{1,2,3}.csv and cumulative_scores.csv)
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
ROUNDS = {1: 100.0, 2: 100.0, 3: 1000.0}


def rank_points(values, n, weight, linear=False):
    """values {team: metric}, higher is better. Ties share the points of the ranks they occupy."""
    order = sorted(values, key=lambda t: -values[t])
    pts, i = {}, 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        f = [(n - r) / n for r in range(i, j + 1)]
        share = weight * sum(x if linear else x * x for x in f) / len(f)
        for t in order[i:j + 1]:
            pts[t] = share
        i = j + 1
    return pts


def read_round(rnd):
    """-> {team: (avg_pnl, notional, orders)} from the organisers' per-round files."""
    if rnd == 3:
        rows = csv.DictReader(open(ROOT / "r3" / "organiser_scoring_linear.csv", newline=""))
        return {r["team"]: (float(r["mean_pnl"]), float(r["customer_notional"]), int(float(r["customer_orders"]))) for r in rows}
    path = ROOT / f"r{rnd}" / "sessions" / "total_pnl.csv"
    rows = csv.DictReader(open(path, newline=""))
    return {r["team"]: (float(r["mean_pnl"]), float(r["customer_notional"]), int(float(r["customer_trades"]))) for r in rows}


def score_round(data, P, linear=False):
    teams = list(data)
    n = len(teams)
    pnl = {t: round(data[t][0], 2) for t in teams}
    notional = {t: round(data[t][1], 2) for t in teams}
    orders = {t: data[t][2] for t in teams}
    elig = [t for t in teams if pnl[t] > 0]
    cust = [t for t in elig if orders[t] >= 1]
    if linear:  # PARTICIPANTS.md: all teams get PnL points; N_p = positive-PnL teams for B and C
        a = rank_points(pnl, n, P, True)
        b = rank_points({t: notional[t] for t in elig}, len(elig), P / 2, True)  # organisers also rank zero-customer teams here
        c = rank_points({t: orders[t] for t in elig}, len(elig), P / 2, True)
    else:
        a = rank_points({t: pnl[t] for t in elig}, n, P)
        b = rank_points({t: notional[t] for t in cust}, n, P / 2)
        c = rank_points({t: orders[t] for t in cust}, n, P / 2)
    return {t: dict(pnl=pnl[t], notional=notional[t], orders=orders[t], pts_pnl=a.get(t, 0.0), pts_volume=b.get(t, 0.0),
                    pts_orders=c.get(t, 0.0), total=a.get(t, 0.0) + b.get(t, 0.0) + c.get(t, 0.0)) for t in teams}


def main():
    linear = "--linear" in sys.argv
    suffix = "_linear_check" if linear else ""
    res = {r: score_round(read_round(r), P, linear) for r, P in ROUNDS.items()}
    for r, d in res.items():
        order = sorted(d, key=lambda t: -d[t]["total"])
        with open(OUT / f"scoring_r{r}{suffix}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["rank", "team", "mean_pnl", "customer_notional", "customer_orders", "points_pnl", "points_volume",
                        "points_orders", "total_points"])
            for i, t in enumerate(order, 1):
                x = d[t]
                w.writerow([i, t, x["pnl"], x["notional"], x["orders"], f'{x["pts_pnl"]:.2f}', f'{x["pts_volume"]:.2f}',
                            f'{x["pts_orders"]:.2f}', f'{x["total"]:.2f}'])
    teams = list(res[1])
    cum = {t: sum(res[r][t]["total"] for r in ROUNDS) for t in teams}
    order = sorted(teams, key=lambda t: -cum[t])
    with open(OUT / f"cumulative_scores{suffix}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rank", "team"] + [f"round{r}_points" for r in ROUNDS] + ["total_points"])
        for i, t in enumerate(order, 1):
            w.writerow([i, t] + [f"{res[r][t]['total']:.2f}" for r in ROUNDS] + [f"{cum[t]:.2f}"])
    print(("LINEAR check" if linear else "QUADRATIC (PS rule)"), "- cumulative")
    for i, t in enumerate(order, 1):
        print(f"{i:>2} {t} " + " ".join(f"{res[r][t]['total']:8.2f}" for r in ROUNDS) + f" | {cum[t]:9.2f}" + ("  <== US" if t == "3089" else ""))


if __name__ == "__main__":
    main()
