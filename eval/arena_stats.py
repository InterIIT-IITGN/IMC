"""Paired differences and bootstrapped points for eval/web_arena.py output files.

    python eval/arena_stats.py eval/out/arena14_holdout.json [eval/out/arena14_train.json ...] --ref kalp_v3
Bootstrap resamples price windows (start rows), keeping all seeds of a window together.
"""
import argparse
import json
import random
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from web_arena import points  # noqa: E402


def load(paths):
    sessions = []
    for i, p in enumerate(paths):
        for s in json.loads(Path(p).read_text())["sessions"]:
            s = dict(s)
            s["_win"] = (i, s["_row"])
            sessions.append(s)
    return sessions


def score(sessions, names):
    m = {n: st.mean(s[n]["pnl"] for s in sessions) for n in names}
    v = {"notional": {n: st.mean(s[n]["notional"] for s in sessions) for n in names},
         "cust": {n: st.mean(s[n]["cust"] for s in sessions) for n in names}}
    return {n: x[0] for n, x in points(m, v).items()}, m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--ref", default="kalp_v3")
    ap.add_argument("--boot", type=int, default=2000)
    a = ap.parse_args()
    sessions = load(a.files)
    names = [k for k in sessions[0] if not k.startswith("_")]
    by_win = defaultdict(list)
    for s in sessions:
        by_win[s["_win"]].append(s)
    wins = list(by_win)

    # paired PnL difference vs ref, SE over windows
    print(f"{len(sessions)} sessions, {len(wins)} price windows\n")
    print(f"| Bot | PnL | paired diff vs {a.ref} ± SE (windows) | sessions better |")
    print("|---|---:|---:|---:|")
    pts0, m0 = score(sessions, names)
    for n in sorted(names, key=lambda n: -m0[n]):
        w = [st.mean(s[n]["pnl"] - s[a.ref]["pnl"] for s in by_win[k]) for k in wins]
        se = st.stdev(w) / len(w) ** 0.5
        better = sum(s[n]["pnl"] > s[a.ref]["pnl"] for s in sessions)
        print(f"| {n} | {m0[n]:+.2f} | {st.mean(w):+.2f} ± {se:.2f} | {better}/{len(sessions)} |")

    # bootstrap over windows
    rng = random.Random(0)
    first_pnl, first_pts, pts_all = defaultdict(int), defaultdict(int), defaultdict(list)
    for _ in range(a.boot):
        samp = [s for k in (rng.choice(wins) for _ in wins) for s in by_win[k]]
        p, m = score(samp, names)
        first_pnl[max(names, key=lambda n: m[n])] += 1
        first_pts[max(names, key=lambda n: p[n])] += 1
        for n in names:
            pts_all[n].append(p[n])
    print("\n| Bot | points | points 5th–95th pct | P(PnL rank 1) | P(points rank 1) |")
    print("|---|---:|---:|---:|---:|")
    for n in sorted(names, key=lambda n: -pts0[n]):
        q = sorted(pts_all[n])
        print(f"| {n} | {pts0[n]:.0f} | {q[int(.05 * len(q))]:.0f}–{q[int(.95 * len(q))]:.0f} | "
              f"{100 * first_pnl[n] / a.boot:.0f}% | {100 * first_pts[n] / a.boot:.0f}% |")


if __name__ == "__main__":
    main()
