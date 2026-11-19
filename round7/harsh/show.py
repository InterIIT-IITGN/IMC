"""Extra tables for an arena23 result file.

    python -m round7.harsh.show round7/harsh/results/x.json [--vs harsh] [--bots harsh,kalp,raj,sayeed]

Prints exchange statistics, flow by customer type (when recorded), and paired PnL / fills / notional differences of the
named bots against `--vs` over the same sessions.
"""
import argparse
import json

import numpy as np


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--vs", default=None)
    ap.add_argument("--bots", default=None)
    a = ap.parse_args(argv)
    d = json.load(open(a.file))
    ps = d["per_session"]
    seeds = sorted(ps, key=int)
    labs = list(ps[seeds[0]].keys())
    bots = a.bots.split(",") if a.bots else labs

    def g(lab, k):
        return np.array([ps[s][lab][k] for s in seeds], dtype=float)

    print(f"{len(seeds)} sessions")
    print(f"{'bot':16s} {'pnl':>8s} {'sd':>7s} {'min':>8s} {'fills':>6s} {'notional':>8s} {'edge':>8s} {'inv':>8s} "
          f"{'fees':>7s} {'impact':>8s} {'exnot':>7s} {'imp/u':>6s} {'pen':>6s} {'cpu':>5s}")
    for lab in bots:
        pnl = g(lab, "pnl"); u = g(lab, "ex_units").mean()
        pen = (g(lab, "pen_int") + g(lab, "pen_end") + g(lab, "pen_mr")).mean()
        print(f"{lab:16s} {pnl.mean():8.0f} {pnl.std():7.0f} {pnl.min():8.0f} {g(lab, 'n_fill').mean():6.0f} "
              f"{g(lab, 'notional').mean() / 1e6:7.2f}M {g(lab, 'edge_fair').mean():8.0f} {g(lab, 'inventory_pnl').mean():8.0f} "
              f"{g(lab, 'fees').mean():7.0f} {g(lab, 'impact_cost').mean():8.0f} {g(lab, 'ex_notional').mean() / 1e6:6.1f}M "
              f"{g(lab, 'impact_cost').mean() / max(u, 1):6.2f} {pen:6.0f} {g(lab, 'cpu').mean():5.0f}")
    if "by_type" in ps[seeds[0]][labs[0]]:
        print("flow by customer type per session: fills / notional / edge vs fair / 4-interval markout")
        for lab in bots:
            parts = []
            for t in ("smart", "dumb", "neutral"):
                v = np.mean([ps[s][lab]["by_type"][t] for s in seeds], axis=0)
                parts.append(f"{t}: {v[0]:5.0f} {v[1] / 1e6:5.2f}M {v[2]:7.0f} {v[3]:7.0f}")
            print(f"  {lab:14s} " + "  ".join(parts))
    if a.vs:
        base = {k: g(a.vs, k) for k in ("pnl", "n_fill", "notional")}
        n = len(seeds)
        print(f"paired differences vs {a.vs} (mean, se):")
        for lab in bots:
            if lab == a.vs:
                continue
            out = []
            for k in ("pnl", "n_fill", "notional"):
                dd = g(lab, k) - base[k]
                out.append(f"{k} {dd.mean():9.0f} ({dd.std(ddof=1) / np.sqrt(n):7.0f})")
            print(f"  {lab:16s} " + "  ".join(out))


if __name__ == "__main__":
    main()
