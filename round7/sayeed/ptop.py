"""Chance that a bot finishes top of a saved 23-team arena (round7/harsh/arena23.py --out FILE), without re-running it.

The arena's own P(1st) breaks ties by list order, so two bots tied on points show 1.00 and 0.00. Here the saved sessions
are resampled with replacement (the live round is a mean over 100 sessions) and ties are counted as ties.

    python round7/sayeed/ptop.py ARENA.json [--bot sayeed] [--team harsh,kalp,raj,sayeed] [--draws 20000]

Two views:
  as run     every bot in the file is ranked, teammates included.
  solo       the other team bots are left out of the ranking: only one of the team's bots is submitted. Approximate:
             the teammates still took RFQs and exchange liquidity inside the sessions.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from round7.harsh.arena23 import points  # noqa: E402


def chances(M, labels, bot, draws, rng):
    n = len(next(iter(M.values()))["pnl"])
    c = dict(top=0, tie=0, pnl1=0, vol1=0, ord1=0, elig=0)
    pts = []
    for _ in range(draws):
        ix = rng.integers(n, size=n)
        p = points({l: float(M[l]["pnl"][ix].mean()) for l in labels}, {l: float(M[l]["notional"][ix].mean()) for l in labels},
                   {l: float(M[l]["n_fill"][ix].mean()) for l in labels})
        mine = p[bot][3]
        best_other = max(p[l][3] for l in labels if l != bot)
        c["top"] += mine > best_other
        c["tie"] += mine == best_other
        c["pnl1"] += p[bot][4] == 0
        c["vol1"] += p[bot][5] == 0
        c["ord1"] += p[bot][6] == 0
        c["elig"] += p[bot][4] is not None
        pts.append(mine)
    return {k: v / draws for k, v in c.items()}, float(np.mean(pts)), float(np.std(pts))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("arena")
    ap.add_argument("--bot", default="sayeed")
    ap.add_argument("--team", default="harsh,kalp,raj,sayeed")
    ap.add_argument("--draws", type=int, default=20000)
    a = ap.parse_args()
    ps = json.loads(Path(a.arena).read_text())["per_session"]
    labels = list(next(iter(ps.values())))
    M = {l: {k: np.array([ps[s][l][k] for s in ps]) for k in ("pnl", "notional", "n_fill")} for l in labels}
    team = [t for t in a.team.split(",") if t in labels]
    print(f"{a.arena}: {len(ps)} sessions, {len(labels)} bots, {a.draws} resamples")
    print(f"{'view':8s} {'bot':8s} {'P(top alone)':>12s} {'P(tied top)':>12s} {'P(1st PnL)':>11s} {'P(1st vol)':>11s} {'P(1st ord)':>11s} "
          f"{'P(PnL>0)':>9s} {'points':>7s} {'sd':>5s}")
    for view in ("as run", "solo"):
        for b in ([a.bot] + [t for t in team if t != a.bot] if view == "as run" else team):
            labs = labels if view == "as run" else [l for l in labels if l == b or l not in team]
            c, m, s = chances(M, labs, b, a.draws, np.random.default_rng(0))
            print(f"{view:8s} {b:8s} {c['top']:12.2f} {c['tie']:12.2f} {c['pnl1']:11.2f} {c['vol1']:11.2f} {c['ord1']:11.2f} "
                  f"{c['elig']:9.2f} {m:7.0f} {s:5.0f}")


if __name__ == "__main__":
    main()
