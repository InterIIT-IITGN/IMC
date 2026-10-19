"""Compare candidates evaluated one at a time against the same field (eval/round_eval.py, one --bots each).

    python eval/final_compare.py v4_sel v4_off v3 v2 v1 --prefix eval/out/final_ --loads 3,36
For each candidate and load: its official points, rank among the N dealers, avg PnL, orders, P(1st),
P(avg <= 0) (window bootstrap), and the paired PnL difference vs the first candidate (same sessions).
"""
import argparse
import json
import random
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from round_score import round_points  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="+")
    ap.add_argument("--prefix", default="eval/out/final_")
    ap.add_argument("--loads", default="3,36")
    ap.add_argument("--boot", type=int, default=1000)
    a = ap.parse_args()
    ref = a.names[0]
    rows = defaultdict(dict)
    for load in a.loads.split(","):
        data = {n: json.loads(Path(f"{a.prefix}{n}.rfq{load}.json").read_text())["sessions"] for n in a.names}
        for n in a.names:
            ss = data[n]
            teams = [k for k in ss[0] if not k.startswith("_")]
            full = round_points(ss, teams, 100.0)
            order = sorted(teams, key=lambda t: -full[t]["total"])
            groups = defaultdict(list)
            for s in ss:
                groups[s["_win"]].append(s)
            keys, rng = list(groups), random.Random(0)
            first = negs = 0
            tot = []
            for _ in range(a.boot):
                samp = [s for k in (rng.choice(keys) for _ in keys) for s in groups[k]]
                r = round_points(samp, teams, 100.0)
                first += max(teams, key=lambda t: r[t]["total"]) == n
                negs += r[n]["avg_pnl"] <= 0
                tot.append(r[n]["total"])
            d = [x[n]["pnl"] - y[ref]["pnl"] for x, y in zip(ss, data[ref])]
            rows[n][load] = dict(pts=full[n]["total"], exp=st.mean(tot), rank=order.index(n) + 1, N=len(teams),
                                 pnl=full[n]["avg_pnl"], orders=full[n]["orders"], first=first / a.boot,
                                 neg=negs / a.boot, d=st.mean(d), dse=st.stdev(d) / len(d) ** .5 if n != ref else 0.0,
                                 best_other=max((t for t in teams if t != n), key=lambda t: full[t]["total"]))
    loads = a.loads.split(",")
    print("| Candidate | " + " | ".join(f"@{l}: exp. points (rank/N) | @{l}: avg PnL (vs {ref}) | @{l}: orders | @{l}: P(1st) / P(avg≤0)"
                                        for l in loads) + " | mean exp. points |")
    print("|---|" + "---:|" * (4 * len(loads) + 1))
    for n in sorted(a.names, key=lambda n: -st.mean(rows[n][l]["exp"] for l in loads)):
        cells = []
        for l in loads:
            r = rows[n][l]
            diff = "" if n == ref else f" ({r['d']:+.2f} ± {r['dse']:.2f})"
            cells += [f"{r['exp']:.0f} ({r['rank']}/{r['N']})", f"{r['pnl']:+.2f}{diff}", f"{r['orders']:.1f}",
                      f"{100 * r['first']:.0f}% / {100 * r['neg']:.0f}%"]
        print(f"| {n} | " + " | ".join(cells) + f" | **{st.mean(rows[n][l]['exp'] for l in loads):.0f}** |")
    print("\nBest other dealer in each run: " + "; ".join(f"{n}@{l}: {rows[n][l]['best_other']}" for n in a.names for l in loads))


if __name__ == "__main__":
    main()
